# File Purpose: Parse trusted regular JSON files into provenance-rich canonical records.
# Primary Functions/Classes: ParsedArchive, canonicalize_message, parse_archive.
# Inputs/Outputs: Immutable local JSON exports in; sorted visible text and tool metadata out.

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import Conversation, Message, ToolEvent
from .privacy import pseudonymize_identifier, redact_text


VISIBLE_CONTENT_TYPES = {"text", "voice_note"}
WHITESPACE_RE = re.compile(r"[ \t]+")
DESIGN_ERROR_RE = re.compile(r"(?i)^\s*(?:error|failed|exception)\b")
PARSER_VERSION = "3"
TRANSFORMATIONS = (
    "visible_text_only",
    "whitespace_normalized",
    "identifier_pseudonymized",
)


@dataclass(slots=True)
class ParsedArchive:
    conversations: list[Conversation]
    projects: list[dict[str, Any]]
    generated_memory_records: int
    user_records: int


def parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        return None


def normalize_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    lines = [
        WHITESPACE_RE.sub(" ", line).strip()
        for line in value.replace("\r\n", "\n").split("\n")
    ]
    return "\n".join(line for line in lines if line).strip()


def _message_sort_key(message: Message) -> tuple[bool, str, str]:
    timestamp = message.created_at.isoformat() if message.created_at else ""
    return message.created_at is None, timestamp, message.uuid


def _content_blocks(message: dict[str, Any]) -> list[dict[str, Any]]:
    content = message.get("content", [])
    if isinstance(content, list):
        return [item for item in content if isinstance(item, dict)]
    if isinstance(content, dict):
        return [content]
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return []


def canonicalize_message(message: dict[str, Any]) -> str:
    visible: list[str] = []
    seen: set[str] = set()
    has_unhidden_visible_block = False
    for block in _content_blocks(message):
        if block.get("type") not in VISIBLE_CONTENT_TYPES:
            continue
        if block.get("hidden") or block.get("thinking_hidden"):
            continue
        has_unhidden_visible_block = True
        text = normalize_text(block.get("text"))
        if text and text not in seen:
            visible.append(text)
            seen.add(text)
    if visible:
        return "\n\n".join(visible)
    if has_unhidden_visible_block:
        return normalize_text(message.get("text"))
    if "content" in message:
        return ""
    return normalize_text(message.get("text"))


def _tool_events(message: dict[str, Any], timestamp: datetime | None) -> list[ToolEvent]:
    blocks = _content_blocks(message)
    result_blocks = [block for block in blocks if block.get("type") == "tool_result"]
    results_by_id = {
        pseudonymize_identifier("tool", block.get("tool_use_id")): bool(
            block.get("is_error", False)
        )
        for block in result_blocks
        if block.get("tool_use_id")
    }
    idless_results = [
        bool(block.get("is_error", False))
        for block in result_blocks
        if not block.get("tool_use_id")
    ]
    use_blocks = [block for block in blocks if block.get("type") == "tool_use"]
    events: list[ToolEvent] = []
    for block in use_blocks:
        tool_id = pseudonymize_identifier(
            "tool", block.get("id") or block.get("tool_use_id")
        )
        name = redact_text(
            str(
                block.get("name")
                or block.get("tool_identifier")
                or block.get("integration_name")
                or "unknown"
            )
        )
        is_error = results_by_id.get(tool_id) if tool_id else None
        if is_error is None and idless_results:
            is_error = idless_results.pop(0)
        events.append(
            ToolEvent(
                name=name,
                tool_use_id=tool_id,
                timestamp=timestamp,
                is_error=is_error,
            )
        )
    return events


def _message_from_export(
    raw: dict[str, Any],
    conversation_uuid: str,
    source_path: str,
    source_sha256: str,
    conversation_index: int,
    message_index: int,
) -> Message:
    timestamp = parse_timestamp(raw.get("created_at"))
    types = Counter(
        str(block.get("type") or "unknown") for block in _content_blocks(raw)
    )
    attachments = raw.get("attachments", [])
    files = raw.get("files", [])
    return Message(
        uuid=pseudonymize_identifier("message", raw.get("uuid")),
        conversation_uuid=conversation_uuid,
        sender=str(raw.get("sender") or "unknown"),
        created_at=timestamp,
        text=canonicalize_message(raw),
        source_kind="conversation",
        source_path=source_path,
        source_pointer=f"/{conversation_index}/chat_messages/{message_index}",
        source_sha256=source_sha256,
        parser_version=PARSER_VERSION,
        transformations=TRANSFORMATIONS,
        redaction_status="not_persisted_raw",
        sequence_index=message_index,
        parent_message_uuid=(
            pseudonymize_identifier("message", raw["parent_message_uuid"])
            if raw.get("parent_message_uuid")
            else None
        ),
        content_types=dict(types),
        attachment_count=len(attachments) if isinstance(attachments, list) else 0,
        file_count=len(files) if isinstance(files, list) else 0,
        tools=_tool_events(raw, timestamp),
    )


def _parse_conversations(path: Path, source_sha256: str) -> list[Conversation]:
    raw_conversations = json.loads(path.read_text(encoding="utf-8"))
    conversations: list[Conversation] = []
    for conversation_index, raw in enumerate(
        raw_conversations if isinstance(raw_conversations, list) else []
    ):
        if not isinstance(raw, dict):
            continue
        conversation_uuid = pseudonymize_identifier("conversation", raw.get("uuid"))
        raw_messages = raw.get("chat_messages", [])
        messages = [
            _message_from_export(
                message,
                conversation_uuid,
                "conversations.json",
                source_sha256,
                conversation_index,
                message_index,
            )
            for message_index, message in enumerate(raw_messages)
            if isinstance(message, dict)
        ]
        conversations.append(
            Conversation(
                uuid=conversation_uuid,
                name=redact_text(normalize_text(raw.get("name"))),
                created_at=parse_timestamp(raw.get("created_at")),
                updated_at=parse_timestamp(raw.get("updated_at")),
                source_kind="conversation",
                messages=sorted(messages, key=_message_sort_key),
            )
        )
    return sorted(conversations, key=lambda item: item.uuid)


def _design_text(content: object) -> str:
    if isinstance(content, str):
        return normalize_text(content)
    if not isinstance(content, (list, dict)):
        return ""
    container = content if isinstance(content, dict) else {"contentBlocks": content}
    blocks = container.get("contentBlocks", [])
    parts: list[str] = []
    seen: set[str] = set()
    if isinstance(blocks, list):
        for block in blocks:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            value = ""
            if block_type == "text":
                value = normalize_text(block.get("text"))
            elif block_type == "user_interjection" and isinstance(block.get("message"), dict):
                value = normalize_text(block["message"].get("content"))
            if value and value not in seen:
                seen.add(value)
                parts.append(value)
    if parts:
        return "\n\n".join(parts)
    if "contentBlocks" in container:
        return ""
    fallback = container.get("text") or container.get("content")
    return normalize_text(fallback)


def _design_content_types(content: object) -> dict[str, int]:
    if not isinstance(content, dict):
        return {"text": 1} if _design_text(content) else {}
    blocks = content.get("contentBlocks", [])
    if not isinstance(blocks, list) or not blocks:
        return {"text": 1} if _design_text(content) else {}
    return dict(
        Counter(
            str(block.get("type") or "unknown")
            for block in blocks
            if isinstance(block, dict)
        )
    )


def _design_attachment_count(content: object) -> int:
    if not isinstance(content, dict):
        return 0
    attachments = content.get("attachments", [])
    count = len(attachments) if isinstance(attachments, list) else 0
    blocks = content.get("contentBlocks", [])
    if isinstance(blocks, list):
        for block in blocks:
            if not isinstance(block, dict) or not isinstance(block.get("message"), dict):
                continue
            nested = block["message"].get("attachments", [])
            if isinstance(nested, list):
                count += len(nested)
    return count


def _design_tool_events(
    content: object, timestamp: datetime | None
) -> list[ToolEvent]:
    if not isinstance(content, dict) or not isinstance(content.get("contentBlocks"), list):
        return []
    events: list[ToolEvent] = []
    for block in content["contentBlocks"]:
        if not isinstance(block, dict) or block.get("type") != "tool_call":
            continue
        tool_call = block.get("toolCall")
        if not isinstance(tool_call, dict):
            continue
        output = tool_call.get("output")
        is_error: bool | None
        if output is None:
            is_error = None
        elif isinstance(output, str):
            is_error = bool(DESIGN_ERROR_RE.search(output))
        else:
            is_error = False
        events.append(
            ToolEvent(
                name=redact_text(normalize_text(tool_call.get("name")) or "unknown"),
                tool_use_id=pseudonymize_identifier("tool", tool_call.get("id")),
                timestamp=timestamp,
                is_error=is_error,
            )
        )
    return events


def _parse_design_chats(
    directory: Path, source_hashes: dict[str, str], source_root: Path
) -> list[Conversation]:
    conversations: list[Conversation] = []
    if not directory.exists():
        return conversations
    for path in sorted(directory.glob("*.json")):
        _validate_regular_file(path, source_root)
        source_path = path.relative_to(source_root).as_posix()
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            continue
        conversation_uuid = pseudonymize_identifier(
            "conversation", raw.get("uuid") or path.stem
        )
        project = raw.get("project") if isinstance(raw.get("project"), dict) else {}
        messages: list[Message] = []
        for message_index, raw_message in enumerate(raw.get("messages", [])):
            if not isinstance(raw_message, dict):
                continue
            role = str(raw_message.get("role") or "unknown")
            sender = "human" if role in {"user", "human"} else "assistant"
            timestamp = parse_timestamp(raw_message.get("created_at"))
            content = raw_message.get("content")
            text = _design_text(content)
            messages.append(
                Message(
                    uuid=pseudonymize_identifier("message", raw_message.get("uuid")),
                    conversation_uuid=conversation_uuid,
                    sender=sender,
                    created_at=timestamp,
                    text=text,
                    source_kind="design_chat",
                    source_path=source_path,
                    source_pointer=f"/messages/{message_index}",
                    source_sha256=source_hashes.get(source_path, ""),
                    parser_version=PARSER_VERSION,
                    transformations=TRANSFORMATIONS,
                    redaction_status="not_persisted_raw",
                    sequence_index=message_index,
                    content_types=_design_content_types(content),
                    attachment_count=_design_attachment_count(content),
                    tools=_design_tool_events(content, timestamp),
                )
            )
        conversations.append(
            Conversation(
                uuid=conversation_uuid,
                name=redact_text(normalize_text(raw.get("title"))),
                created_at=parse_timestamp(raw.get("created_at")),
                updated_at=parse_timestamp(raw.get("updated_at")),
                source_kind="design_chat",
                messages=sorted(messages, key=_message_sort_key),
                project_uuid=pseudonymize_identifier("project", project.get("uuid"))
                if project.get("uuid")
                else None,
                project_name=redact_text(normalize_text(project.get("name"))) or None,
            )
        )
    return sorted(conversations, key=lambda item: item.uuid)


def _validate_regular_file(path: Path, source_root: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Source JSON entries must be regular non-symlink files")
    try:
        path.resolve().relative_to(source_root.resolve())
    except ValueError as error:
        raise ValueError("Source JSON entry resolves outside source root") from error


def _read_list_count(path: Path, source_root: Path) -> int:
    if not path.exists():
        return 0
    _validate_regular_file(path, source_root)
    value = json.loads(path.read_text(encoding="utf-8"))
    return len(value) if isinstance(value, list) else 1


def parse_archive(
    source_dir: Path, source_hashes: dict[str, str] | None = None
) -> ParsedArchive:
    source_hashes = source_hashes or {}
    conversations_path = source_dir / "conversations.json"
    if not conversations_path.is_file():
        raise FileNotFoundError("Required conversations.json export file was not found")
    _validate_regular_file(conversations_path, source_dir)
    conversations = _parse_conversations(
        conversations_path, source_hashes.get("conversations.json", "")
    )
    conversations.extend(
        _parse_design_chats(source_dir / "design_chats", source_hashes, source_dir)
    )
    projects: list[dict[str, Any]] = []
    projects_dir = source_dir / "projects"
    if projects_dir.exists():
        for path in sorted(projects_dir.glob("*.json")):
            _validate_regular_file(path, source_dir)
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                projects.append(
                    {
                        "uuid": pseudonymize_identifier("project", value.get("uuid")),
                        "name": redact_text(normalize_text(value.get("name"))),
                        "created_at": (
                            parse_timestamp(value.get("created_at")).isoformat().replace(
                                "+00:00", "Z"
                            )
                            if parse_timestamp(value.get("created_at"))
                            else None
                        ),
                        "updated_at": (
                            parse_timestamp(value.get("updated_at")).isoformat().replace(
                                "+00:00", "Z"
                            )
                            if parse_timestamp(value.get("updated_at"))
                            else None
                        ),
                    }
                )
    return ParsedArchive(
        conversations=sorted(
            conversations,
            key=lambda item: (item.source_kind, item.uuid),
        ),
        projects=sorted(projects, key=lambda item: str(item.get("uuid") or "")),
        generated_memory_records=_read_list_count(
            source_dir / "memories.json", source_dir
        ),
        user_records=_read_list_count(source_dir / "users.json", source_dir),
    )
