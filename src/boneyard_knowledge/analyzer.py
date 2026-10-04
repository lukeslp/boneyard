# File Purpose: Compute deterministic aggregate and Canvas-ready archive metrics.
# Primary Functions/Classes: analyze_archive and metric-specific helper functions.
# Inputs/Outputs: ParsedArchive in; timezone-explicit counts, rates, themes, and lifelines out.

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any, Iterable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .models import Conversation, Message
from .parser import ParsedArchive, normalize_text
from .taxonomy import THEME_TAXONOMY, classify_themes


URL_RE = re.compile(r"https?://[^\s<>()\[\]{}\"']+", re.IGNORECASE)
OPEN_LOOP_RE = re.compile(
    r"(?i)\b(?:todo|to-do|later|next|follow up|revisit|unfinished|remaining|"
    r"still need|need to|should|could we|can you|please|idea|plan to)\b"
)
PROJECT_STOPWORDS = {"the", "for", "and", "with", "project", "system", "tool"}
SESSION_GAP_SECONDS = 30 * 60
UTC_LABEL = "UTC"
LOCAL_TIMEZONE = ZoneInfo("America/Los_Angeles")
WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def isoformat(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None


def _human_messages(conversations: Iterable[Conversation]) -> list[Message]:
    return [
        message
        for conversation in conversations
        for message in conversation.messages
        if message.sender == "human" and message.text
    ]


def _calendar_counts(
    messages: list[Message], timezone: ZoneInfo | None
) -> dict[str, dict[str, int]]:
    timestamped = sorted(
        (message for message in messages if message.created_at),
        key=lambda message: (
            message.created_at.isoformat() if message.created_at else "",
            message.uuid,
        ),
    )
    monthly: Counter[str] = Counter()
    weekday: Counter[str] = Counter()
    hourly: Counter[str] = Counter()
    for message in timestamped:
        assert message.created_at is not None
        timestamp = (
            message.created_at.astimezone(timezone)
            if timezone is not None
            else message.created_at
        )
        monthly[timestamp.strftime("%Y-%m")] += 1
        weekday[timestamp.strftime("%A")] += 1
        hourly[f"{timestamp.hour:02d}"] += 1
    return {
        "monthly": dict(sorted(monthly.items())),
        "weekday": {day: weekday.get(day, 0) for day in WEEKDAYS},
        "hour": {f"{hour:02d}": hourly.get(f"{hour:02d}", 0) for hour in range(24)},
    }


def _monthly_conversation_starts(
    conversations: list[Conversation],
) -> dict[str, int]:
    starts = Counter(
        conversation.created_at.strftime("%Y-%m")
        for conversation in conversations
        if conversation.created_at
    )
    return dict(sorted(starts.items()))


def _activity(
    messages: list[Message], conversations: list[Conversation]
) -> dict[str, Any]:
    utc = _calendar_counts(messages, None)
    local = _calendar_counts(messages, LOCAL_TIMEZONE)
    return {
        "basis": "canonical visible human messages; UTC retains exported instant semantics",
        "monthly": utc["monthly"],
        "weekday": utc["weekday"],
        "hour": utc["hour"],
        "utc": {
            "timezone": UTC_LABEL,
            **utc,
        },
        "america_los_angeles": {
            "timezone": "America/Los_Angeles",
            **local,
        },
        "monthly_conversation_starts": _monthly_conversation_starts(conversations),
    }


def _sessions(messages: list[Message]) -> dict[str, Any]:
    timestamps = sorted(message.created_at for message in messages if message.created_at)
    if not timestamps:
        return {
            "gap_minutes": 30,
            "session_count": 0,
            "active_seconds": 0,
            "median_session_seconds": 0,
            "max_session_seconds": 0,
        }
    durations: list[float] = []
    start = previous = timestamps[0]
    for timestamp in timestamps[1:]:
        if (timestamp - previous).total_seconds() > SESSION_GAP_SECONDS:
            durations.append((previous - start).total_seconds())
            start = timestamp
        previous = timestamp
    durations.append((previous - start).total_seconds())
    return {
        "definition": "A new session begins after more than 30 minutes between visible human messages.",
        "gap_minutes": 30,
        "session_count": len(durations),
        "active_seconds": int(sum(durations)),
        "median_session_seconds": int(median(durations)),
        "max_session_seconds": int(max(durations)),
    }


def _depth(conversations: list[Conversation]) -> dict[str, Any]:
    depths = [len(conversation.messages) for conversation in conversations]
    human_depths = [
        sum(message.sender == "human" for message in conversation.messages)
        for conversation in conversations
    ]
    sorted_depths = sorted(depths)
    p90_index = max(0, math.ceil(len(sorted_depths) * 0.9) - 1) if sorted_depths else 0
    buckets = {
        "0": sum(depth == 0 for depth in depths),
        "1-2": sum(1 <= depth <= 2 for depth in depths),
        "3-5": sum(3 <= depth <= 5 for depth in depths),
        "6-10": sum(6 <= depth <= 10 for depth in depths),
        "11-25": sum(11 <= depth <= 25 for depth in depths),
        "26-50": sum(26 <= depth <= 50 for depth in depths),
        "51+": sum(depth >= 51 for depth in depths),
    }
    return {
        "conversation_count": len(conversations),
        "message_count": sum(depths),
        "human_message_count": sum(human_depths),
        "average_messages": round(sum(depths) / len(depths), 3) if depths else 0,
        "median_messages": median(depths) if depths else 0,
        "p90_messages": sorted_depths[p90_index] if sorted_depths else 0,
        "max_messages": max(depths, default=0),
        "empty_conversations": sum(depth == 0 for depth in depths),
        "buckets": buckets,
    }


def _content_counts(conversations: list[Conversation]) -> dict[str, Any]:
    block_types: Counter[str] = Counter()
    attachments = files = 0
    for conversation in conversations:
        for message in conversation.messages:
            block_types.update(message.content_types)
            attachments += message.attachment_count
            files += message.file_count
    return {
        "blocks_by_type": dict(sorted(block_types.items())),
        "total_blocks": sum(block_types.values()),
        "attachments": attachments,
        "file_references": files,
    }


def _tool_metrics(conversations: list[Conversation]) -> dict[str, Any]:
    events = [
        event
        for conversation in conversations
        for message in conversation.messages
        for event in message.tools
    ]
    names = Counter(event.name for event in events)
    errors = sum(event.is_error is True for event in events)
    successes = sum(event.is_error is False for event in events)
    missing_results = sum(event.is_error is None for event in events)
    total_messages = sum(len(conversation.messages) for conversation in conversations)
    by_tool: dict[str, dict[str, Any]] = {}
    for name in sorted(names, key=str.casefold):
        named_events = [event for event in events if event.name == name]
        monthly = Counter(
            event.timestamp.strftime("%Y-%m")
            for event in named_events
            if event.timestamp
        )
        by_tool[name] = {
            "calls": len(named_events),
            "successes": sum(event.is_error is False for event in named_events),
            "errors": sum(event.is_error is True for event in named_events),
            "missing_results": sum(event.is_error is None for event in named_events),
            "error_rate": round(
                sum(event.is_error is True for event in named_events) / len(named_events),
                6,
            ),
            "monthly_calls": dict(sorted(monthly.items())),
        }
    return {
        "calls": len(events),
        "successes": successes,
        "errors": errors,
        "missing_results": missing_results,
        "error_rate": round(errors / len(events), 6) if events else 0,
        "use_rate_per_message": round(len(events) / total_messages, 6) if total_messages else 0,
        "by_name": dict(sorted(names.items(), key=lambda item: (-item[1], item[0]))),
        "by_tool": by_tool,
    }


def _workflows(conversations: list[Conversation]) -> list[dict[str, Any]]:
    occurrences: Counter[tuple[str, ...]] = Counter()
    conversation_occurrences: defaultdict[tuple[str, ...], set[str]] = defaultdict(set)
    for conversation in conversations:
        sequence = [
            event.name
            for message in conversation.messages
            for event in message.tools
            if event.is_error is False
        ]
        for length in range(2, 6):
            for index in range(0, len(sequence) - length + 1):
                workflow = tuple(sequence[index : index + length])
                occurrences[workflow] += 1
                conversation_occurrences[workflow].add(conversation.uuid)
    return [
        {
            "sequence": list(workflow),
            "length": len(workflow),
            "occurrences": count,
            "conversation_count": len(conversation_occurrences[workflow]),
        }
        for workflow, count in sorted(
            occurrences.items(), key=lambda item: (-item[1], len(item[0]), item[0])
        )
        if count >= 2
    ]


def _themes(messages: list[Message]) -> dict[str, Any]:
    message_counts: Counter[str] = Counter()
    conversation_ids: defaultdict[str, set[str]] = defaultdict(set)
    monthly_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    monthly_totals: Counter[str] = Counter()
    for message in messages:
        labels = classify_themes(message.text)
        month = message.created_at.strftime("%Y-%m") if message.created_at else None
        if month:
            monthly_totals[month] += 1
        for label in labels:
            message_counts[label] += 1
            conversation_ids[label].add(message.conversation_uuid)
            if month:
                monthly_counts[month][label] += 1
    monthly_count_output = {
        month: {
            label: monthly_counts[month].get(label, 0)
            for label in THEME_TAXONOMY
        }
        for month in sorted(monthly_totals)
    }
    monthly_shares = {
        month: {
            label: round(count / monthly_totals[month], 6)
            for label, count in monthly_count_output[month].items()
        }
        for month in sorted(monthly_count_output)
    }
    return {
        "method": "case-insensitive whole-keyword matching; messages may have multiple labels",
        "taxonomy": {label: list(keywords) for label, keywords in THEME_TAXONOMY.items()},
        "message_counts": dict(sorted(message_counts.items(), key=lambda item: (-item[1], item[0]))),
        "conversation_counts": {
            label: len(conversation_ids[label])
            for label in sorted(conversation_ids, key=lambda item: (-len(conversation_ids[item]), item))
        },
        "unclassified_messages": sum(not classify_themes(message.text) for message in messages),
        "monthly_counts": monthly_count_output,
        "monthly_shares": monthly_shares,
        "monthly_share_denominator": "all canonical visible human messages in the UTC month",
    }


def _source_kind_counts(conversations: list[Conversation]) -> dict[str, dict[str, int]]:
    kinds = sorted({conversation.source_kind for conversation in conversations})
    output: dict[str, dict[str, int]] = {}
    for kind in kinds:
        selected = [
            conversation for conversation in conversations if conversation.source_kind == kind
        ]
        messages = [message for conversation in selected for message in conversation.messages]
        output[kind] = {
            "conversations": len(selected),
            "messages": len(messages),
            "human_messages": sum(message.sender == "human" for message in messages),
            "assistant_messages": sum(message.sender != "human" for message in messages),
            "tool_calls": sum(len(message.tools) for message in messages),
        }
    return output


def normalized_domains(messages: list[Message]) -> Counter[str]:
    domains: Counter[str] = Counter()
    for message in messages:
        for raw_url in URL_RE.findall(message.text):
            url = raw_url.rstrip(".,;:!?")
            hostname = (urlsplit(url).hostname or "").casefold().rstrip(".")
            if hostname.startswith("www."):
                hostname = hostname[4:]
            if hostname:
                domains[hostname] += 1
    return domains


def _open_loop_metrics(messages: list[Message]) -> dict[str, Any]:
    matches = [message for message in messages if OPEN_LOOP_RE.search(message.text)]
    by_month: Counter[str] = Counter()
    for message in matches:
        if message.created_at:
            by_month[message.created_at.strftime("%Y-%m")] += 1
    return {
        "method": "Visible human messages containing an explicit future/request/open-work marker.",
        "signal_count": len(matches),
        "conversation_count": len({message.conversation_uuid for message in matches}),
        "by_month": dict(sorted(by_month.items())),
    }


def _project_tokens(name: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9]{3,}", name.casefold())
        if token not in PROJECT_STOPWORDS
    ]


def _project_lifelines(
    conversations: list[Conversation], projects: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    lifelines: list[dict[str, Any]] = []
    for project in projects:
        uuid = str(project.get("uuid") or "")
        name = normalize_text(project.get("name"))
        tokens = _project_tokens(name)
        matched = []
        for conversation in conversations:
            if conversation.project_uuid == uuid:
                matched.append(conversation)
                continue
            haystack = f"{conversation.name}\n" + "\n".join(
                message.text for message in conversation.messages if message.sender == "human"
            )
            lowered = haystack.casefold()
            if tokens and all(token in lowered for token in tokens):
                matched.append(conversation)
        dates = [
            date
            for conversation in matched
            for date in (conversation.created_at, conversation.updated_at)
            if date
        ]
        lifelines.append(
            {
                "project_uuid": uuid,
                "project_label": f"Project {uuid.rsplit('-', 1)[-1][:8]}",
                "export_created_date": (
                    str(project.get("created_at"))[:10]
                    if project.get("created_at")
                    else None
                ),
                "export_updated_date": (
                    str(project.get("updated_at"))[:10]
                    if project.get("updated_at")
                    else None
                ),
                "matched_conversations": len({item.uuid for item in matched}),
                "first_matched_date": min(dates).date().isoformat() if dates else None,
                "last_matched_date": max(dates).date().isoformat() if dates else None,
                "match_method": "direct design-chat project UUID or all significant project-name tokens",
            }
        )
    return lifelines


def _data_quality(archive: ParsedArchive) -> dict[str, Any]:
    conversations = archive.conversations
    messages = [message for conversation in conversations for message in conversation.messages]
    message_ids = Counter(message.uuid for message in messages if message.uuid)
    conversation_ids = Counter(conversation.uuid for conversation in conversations if conversation.uuid)
    known_message_ids = set(message_ids)
    return {
        "generated_memory_records_excluded_from_evidence": archive.generated_memory_records,
        "user_records_excluded_from_evidence": archive.user_records,
        "messages_missing_timestamp": sum(message.created_at is None for message in messages),
        "conversations_missing_timestamp": sum(
            conversation.created_at is None for conversation in conversations
        ),
        "empty_visible_messages": sum(not message.text for message in messages),
        "duplicate_message_uuid_count": sum(count - 1 for count in message_ids.values() if count > 1),
        "duplicate_conversation_uuid_count": sum(
            count - 1 for count in conversation_ids.values() if count > 1
        ),
        "orphan_parent_references": sum(
            bool(message.parent_message_uuid)
            and message.parent_message_uuid not in known_message_ids
            for message in messages
        ),
    }


def analyze_archive(archive: ParsedArchive) -> dict[str, Any]:
    conversations = archive.conversations
    humans = _human_messages(conversations)
    domains = normalized_domains(humans)
    return {
        "metric_definitions": {
            "activity": "Counts canonical visible human messages, not assistant turns.",
            "active_time": "Elapsed time inside 30-minute-gap sessions; singleton sessions add zero seconds.",
            "tool_error": (
                "Standard calls use matching tool_result is_error; design-chat calls "
                "are errors only when visible output begins with error, failed, or exception."
            ),
            "workflow": "Contiguous windows of 2-5 successful tool calls, retained at two or more occurrences.",
            "themes": "Deterministic multi-label keyword matches over canonical visible human text.",
            "calendar_timezones": (
                "UTC is canonical; America/Los_Angeles is derived with IANA timezone rules."
            ),
        },
        "activity": _activity(humans, conversations),
        "source_kinds": _source_kind_counts(conversations),
        "conversation_depth": _depth(conversations),
        "sessionized_active_time": _sessions(humans),
        "content_counts": _content_counts(conversations),
        "tools": _tool_metrics(conversations),
        "themes": _themes(humans),
        "resources": {
            "url_count": sum(domains.values()),
            "domains": dict(sorted(domains.items(), key=lambda item: (-item[1], item[0]))),
        },
        "repeated_tool_workflows": _workflows(conversations),
        "open_loops": _open_loop_metrics(humans),
        "project_lifelines": _project_lifelines(conversations, archive.projects),
        "data_quality": _data_quality(archive),
    }
