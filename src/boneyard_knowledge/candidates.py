# File Purpose: Build concise drafts from causal, provenance-rich eligible evidence.
# Primary Functions/Classes: CandidateGeneration and generate_candidates.
# Inputs/Outputs: Canonical records in; sorted screened drafts and exclusion counts out.

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

from .analyzer import URL_RE
from .models import Candidate, Conversation, Evidence, Message
from .privacy import screen_candidate
from .taxonomy import classify_themes


DURABLE_MEMORY_RE = re.compile(
    r"(?i)^i\s+(?:"
    r"prefer\b|like\b|always\b|never\b|usually\b|typically\b|avoid\b|"
    r"work\s+primarily\b|"
    r"use\b.{0,100}\b(?:by\s+default|as\s+(?:my|the)\s+default)\b"
    r")"
)
REQUEST_RE = re.compile(
    r"(?i)(?:^|\b)(please\s+)?(build|create|implement|add|fix|write|generate|"
    r"design|analyze|analyse|review|refactor|debug|update)\b"
)
PROMPT_ARTIFACT_RE = re.compile(
    r"(?i)(<system|system prompt|project prompt|you are (?:an?|the)|"
    r"begin (?:system|project) instructions)"
)
IDEA_RE = re.compile(
    r"(?i)\b(?:todo|to-do|later|next|follow up|revisit|unfinished|remaining|"
    r"still need|need to|should|idea|plan to|i want|i need|"
    r"please\s+(?:build|create|implement|add|fix|write|generate|design|update))\b"
)
SAVE_WORKFLOW_RE = re.compile(
    r"(?i)\b(?:save|remember|capture|keep)\s+(?:this|that|the)?\s*"
    r"(?:workflow|recipe|process)|turn\s+this\s+into\s+(?:a\s+)?skill\b"
)
TRANSIENT_RE = re.compile(r"(?i)\b(?:today|right now|currently|this time|for now)\b")
SENTENCE_RE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")
WORD_RE = re.compile(r"[a-z0-9][a-z0-9_+-]*", re.IGNORECASE)
MEMORY_LIMIT = 180
ALGORITHM_VERSION = "3"


@dataclass(slots=True)
class CandidateGeneration:
    candidates: list[Candidate]
    exclusion_counts: dict[str, int]


def _stable_id(kind: str, statement: str) -> str:
    digest = hashlib.sha256(f"{kind}\0{statement.casefold()}".encode()).hexdigest()[:16]
    return f"{kind}-{digest}"


def _evidence(message: Message) -> Evidence:
    return Evidence(
        conversation_uuid=message.conversation_uuid,
        message_uuid=message.uuid,
        observed_at=message.created_at.date().isoformat() if message.created_at else None,
        source_path=message.source_path,
        source_pointer=message.source_pointer,
        source_sha256=message.source_sha256,
        parser_version=message.parser_version,
        algorithm_version=ALGORITHM_VERSION,
        transformations=[*message.transformations, "candidate_category_screened"],
        redaction_status="category_screened",
    )


def _bounds(messages: Iterable[Message]) -> tuple[str | None, str | None]:
    timestamps = sorted(message.created_at for message in messages if message.created_at)
    if not timestamps:
        return None, None
    return timestamps[0].date().isoformat(), timestamps[-1].date().isoformat()


def _candidate(
    kind: str,
    statement: str,
    messages: list[Message],
    score: float,
    rationale: str,
    contradictions: list[str] | None = None,
) -> Candidate:
    unique_messages = sorted(
        {
            (message.conversation_uuid, message.uuid): message
            for message in messages
        }.values(),
        key=lambda message: (
            message.created_at.isoformat() if message.created_at else "",
            message.conversation_uuid,
            message.uuid,
        ),
    )
    first_seen, last_seen = _bounds(unique_messages)
    confidence = "high" if score >= 0.8 else "medium" if score >= 0.55 else "low"
    return Candidate(
        id=_stable_id(kind, statement),
        kind=kind,
        statement=statement,
        score=round(min(1.0, max(0.0, score)), 3),
        confidence=confidence,
        sensitivity="category_screened",
        first_seen=first_seen,
        last_seen=last_seen,
        evidence=[_evidence(message) for message in unique_messages],
        contradictions=contradictions or [],
        contradiction_status="not_evaluated",
        status="draft",
        rationale=rationale,
    )


def _human_conversation_messages(conversations: list[Conversation]) -> list[Message]:
    return [
        message
        for conversation in conversations
        for message in conversation.messages
        if message.sender == "human"
        and message.source_kind == "conversation"
        and message.text
    ]


def _safe_statement(text: str, prefix: str = "", limit: int = MEMORY_LIMIT) -> str | None:
    if PROMPT_ARTIFACT_RE.search(text):
        return None
    screened = screen_candidate(text)
    if not screened.allowed:
        return None
    compact = " ".join(screened.redacted_text.split())
    if len(compact) > limit:
        compact = compact[: limit - 1].rstrip() + "…"
    return f"{prefix}{compact}" if compact else None


def _base_evidence_eligible(message: Message) -> bool:
    return (
        message.sender == "human"
        and message.source_kind == "conversation"
        and bool(message.text)
        and message.attachment_count == 0
        and not PROMPT_ARTIFACT_RE.search(message.text)
        and screen_candidate(message.text).allowed
    )


def _sentences(text: str) -> list[str]:
    return [
        " ".join(match.group(0).split())
        for match in SENTENCE_RE.finditer(text)
        if match.group(0).strip()
    ]


def _memory_candidates(messages: list[Message]) -> list[Candidate]:
    grouped: defaultdict[str, list[Message]] = defaultdict(list)
    display: dict[str, str] = {}
    for message in messages:
        if not _base_evidence_eligible(message):
            continue
        for sentence in _sentences(message.text):
            if (
                "?" in sentence
                or len(sentence) > MEMORY_LIMIT
                or URL_RE.search(sentence)
                or TRANSIENT_RE.search(sentence)
                or not DURABLE_MEMORY_RE.match(sentence)
            ):
                continue
            statement = _safe_statement(sentence, limit=MEMORY_LIMIT)
            if not statement:
                continue
            key = " ".join(WORD_RE.findall(statement.casefold()))
            grouped[key].append(message)
            display[key] = statement
    candidates: list[Candidate] = []
    for key, evidence_messages in grouped.items():
        repetition = len({message.conversation_uuid for message in evidence_messages})
        score = 0.62 + min(0.28, 0.08 * (repetition - 1))
        candidates.append(
            _candidate(
                "memory",
                display[key],
                evidence_messages,
                score,
                "Concise durable first-person sentence from direct human conversation text.",
            )
        )
    return candidates


def _request_workflows(
    conversations: list[Conversation],
) -> dict[tuple[str, str], tuple[str, ...]]:
    workflows: dict[tuple[str, str], tuple[str, ...]] = {}
    for conversation in conversations:
        current_request: Message | None = None
        associated: list[str] = []
        for message in sorted(
            conversation.messages,
            key=lambda item: item.sequence_index,
        ):
            if message.sender == "human":
                if current_request is not None:
                    workflows[
                        (current_request.conversation_uuid, current_request.uuid)
                    ] = tuple(associated)
                current_request = message
                associated = []
            elif current_request is not None:
                associated.extend(
                    event.name for event in message.tools if event.is_error is False
                )
        if current_request is not None:
            workflows[(current_request.conversation_uuid, current_request.uuid)] = tuple(
                associated
            )
    return workflows


def _request_signature(message: Message) -> tuple[str, tuple[str, ...]] | None:
    match = REQUEST_RE.search(message.text)
    if not match:
        return None
    action = match.group(2).casefold()
    themes = tuple(classify_themes(message.text))
    return action, themes


def _skill_candidates(
    conversations: list[Conversation], messages: list[Message]
) -> list[Candidate]:
    workflows = _request_workflows(conversations)
    grouped: defaultdict[tuple[str, tuple[str, ...]], list[Message]] = defaultdict(list)
    for message in messages:
        if not _base_evidence_eligible(message):
            continue
        signature = _request_signature(message)
        if signature and workflows.get((message.conversation_uuid, message.uuid)):
            grouped[signature].append(message)
    candidates: list[Candidate] = []
    for (action, themes), evidence_messages in grouped.items():
        conversations_seen = {message.conversation_uuid for message in evidence_messages}
        explicitly_saved = any(SAVE_WORKFLOW_RE.search(message.text) for message in evidence_messages)
        if len(conversations_seen) < 3 and not explicitly_saved:
            continue
        tool_counts = Counter(
            tool
            for evidence_message in evidence_messages
            for tool in workflows.get(
                (evidence_message.conversation_uuid, evidence_message.uuid), ()
            )
        )
        tools = [
            name
            for name, _count in sorted(
                tool_counts.items(),
                key=lambda item: (-item[1], item[0].casefold()),
            )[:5]
        ]
        theme_text = " and ".join(label.replace("_", " ") for label in themes) or "general"
        tool_text = ", ".join(tools) if tools else "recorded successful tools"
        statement = (
            f"Recipe: {action.capitalize()} {theme_text} work with {tool_text}."
        )
        score = 0.58 + min(0.3, 0.08 * len(conversations_seen)) + min(0.08, 0.02 * len(tools))
        candidates.append(
            _candidate(
                "skill",
                statement,
                evidence_messages,
                score,
                "Repeated direct human request with common successful tools; explicit saves bypass the three-conversation threshold.",
            )
        )
    return candidates


def _resource_candidates(messages: list[Message]) -> list[Candidate]:
    grouped: defaultdict[str, dict[tuple[str, str], Message]] = defaultdict(dict)
    for message in messages:
        if not _base_evidence_eligible(message):
            continue
        for raw_url in URL_RE.findall(message.text):
            from urllib.parse import urlsplit

            hostname = (urlsplit(raw_url.rstrip(".,;:!?")).hostname or "").casefold().rstrip(".")
            if hostname.startswith("www."):
                hostname = hostname[4:]
            if hostname:
                grouped[hostname][
                    (message.conversation_uuid, message.uuid)
                ] = message
    return [
        _candidate(
            "resource",
            f"Resource domain: {domain}",
            list(evidence_by_message.values()),
            0.45
            + min(0.25, 0.04 * len(evidence_by_message))
            + min(
                0.2,
                0.04
                * len(
                    {
                        message.conversation_uuid
                        for message in evidence_by_message.values()
                    }
                ),
            ),
            "Domain normalized from distinct visible human messages and conversations; repeated URLs do not increase score.",
        )
        for domain, evidence_by_message in grouped.items()
    ]


def _tool_candidates(conversations: list[Conversation]) -> list[Candidate]:
    grouped: defaultdict[str, list[Message]] = defaultdict(list)
    counts: Counter[str] = Counter()
    for conversation in conversations:
        for message in conversation.messages:
            for event in message.tools:
                counts[event.name] += 1
                grouped[event.name].append(message)
    return [
        _candidate(
            "tool",
            f"Observed tool: {name}",
            grouped[name],
            0.45 + min(0.4, 0.03 * count),
            "Observed tool invocation; this is usage evidence, not corroboration of a human fact.",
        )
        for name, count in counts.items()
        if count >= 2
    ]


def _idea_candidates(messages: list[Message]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for message in messages:
        if not _base_evidence_eligible(message) or not IDEA_RE.search(message.text):
            continue
        relevant = next(
            (sentence for sentence in _sentences(message.text) if IDEA_RE.search(sentence)),
            message.text,
        )
        statement = _safe_statement(relevant, prefix="Open loop: ", limit=280)
        if statement:
            candidates.append(
                _candidate(
                    "idea",
                    statement,
                    [message],
                    0.42,
                    "Single explicit future/request/open-work marker; completion state is not inferred.",
                )
            )
    return candidates


def _exclusion_counts(
    conversations: list[Conversation], generated_memory_records: int
) -> dict[str, int]:
    messages = [message for conversation in conversations for message in conversation.messages]
    direct_humans = [
        message
        for message in messages
        if message.sender == "human" and message.source_kind == "conversation" and message.text
    ]
    return {
        "assistant": sum(message.sender != "human" for message in messages),
        "design_chat": sum(message.source_kind == "design_chat" for message in messages),
        "generated_memory": generated_memory_records,
        "attachment": sum(message.attachment_count > 0 for message in direct_humans),
        "prompt_artifact": sum(bool(PROMPT_ARTIFACT_RE.search(message.text)) for message in direct_humans),
        "sensitive": sum(not screen_candidate(message.text).allowed for message in direct_humans),
        "question_or_transient_request": sum(
            "?" in message.text
            or bool(TRANSIENT_RE.search(message.text))
            or bool(IDEA_RE.search(message.text))
            for message in direct_humans
        ),
    }


def generate_candidates(
    conversations: list[Conversation], generated_memory_records: int = 0
) -> CandidateGeneration:
    humans = _human_conversation_messages(conversations)
    candidates = (
        _memory_candidates(humans)
        + _skill_candidates(conversations, humans)
        + _resource_candidates(humans)
        + _tool_candidates(conversations)
        + _idea_candidates(humans)
    )
    unique: dict[str, Candidate] = {}
    for candidate in candidates:
        screened = screen_candidate(candidate.statement)
        if not screened.allowed:
            continue
        candidate.statement = screened.redacted_text
        candidate.id = _stable_id(candidate.kind, candidate.statement)
        unique[candidate.id] = candidate
    return CandidateGeneration(
        candidates=sorted(
            unique.values(),
            key=lambda item: (item.kind, -item.score, item.id),
        ),
        exclusion_counts=_exclusion_counts(conversations, generated_memory_records),
    )
