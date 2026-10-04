# File Purpose: Define canonical records with resolvable, privacy-reduced provenance.
# Primary Functions/Classes: Message, Conversation, ToolEvent, Evidence, Candidate.
# Inputs/Outputs: Parsed export fields in; normalized records and provenance metadata out.

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class ToolEvent:
    name: str
    tool_use_id: str
    timestamp: datetime | None
    is_error: bool | None = None


@dataclass(slots=True)
class Message:
    uuid: str
    conversation_uuid: str
    sender: str
    created_at: datetime | None
    text: str
    source_kind: str
    source_path: str
    source_pointer: str
    source_sha256: str
    parser_version: str
    transformations: tuple[str, ...]
    redaction_status: str
    sequence_index: int
    parent_message_uuid: str | None = None
    content_types: dict[str, int] = field(default_factory=dict)
    attachment_count: int = 0
    file_count: int = 0
    tools: list[ToolEvent] = field(default_factory=list)


@dataclass(slots=True)
class Conversation:
    uuid: str
    name: str
    created_at: datetime | None
    updated_at: datetime | None
    source_kind: str
    messages: list[Message]
    project_uuid: str | None = None
    project_name: str | None = None


@dataclass(slots=True)
class Evidence:
    conversation_uuid: str
    message_uuid: str
    observed_at: str | None
    source_path: str
    source_pointer: str
    source_sha256: str
    parser_version: str
    algorithm_version: str
    transformations: list[str]
    redaction_status: str


@dataclass(slots=True)
class Candidate:
    id: str
    kind: str
    statement: str
    score: float
    confidence: str
    sensitivity: str
    first_seen: str | None
    last_seen: str | None
    evidence: list[Evidence]
    contradictions: list[str]
    contradiction_status: str
    status: str
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
