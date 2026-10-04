# File Purpose: Persist deterministic artifacts with symlink-safe atomic filesystem writes.
# Primary Functions/Classes: source_inventory and write_outputs.
# Inputs/Outputs: Screened deterministic records in; mode-0600 local artifacts out.

from __future__ import annotations

import hashlib
import html
import json
import os
import sqlite3
import stat
import tempfile
from pathlib import Path
from typing import Any

from .models import Candidate, Conversation
from .privacy import redact_text


PRIVATE_MODE = 0o600
DIRECTORY_MODE = 0o700


def _markdown_safe(value: object) -> str:
    escaped = html.escape(redact_text(str(value or "")), quote=True)
    for character, entity in (
        ("\\", "&#92;"),
        ("`", "&#96;"),
        ("[", "&#91;"),
        ("]", "&#93;"),
        ("*", "&#42;"),
        ("_", "&#95;"),
        ("#", "&#35;"),
    ):
        escaped = escaped.replace(character, entity)
    return escaped


def source_inventory(source_dir: Path) -> list[dict[str, Any]]:
    if source_dir.is_symlink() or not source_dir.is_dir():
        raise ValueError("Source root must be a regular non-symlink directory")
    source_root = source_dir.resolve()
    inventory: list[dict[str, Any]] = []
    paths: list[Path] = []
    for root, directories, files in os.walk(source_dir, followlinks=False):
        root_path = Path(root)
        for directory in directories:
            if (root_path / directory).is_symlink():
                raise ValueError("Source directories must not contain symlinks")
        for filename in files:
            path = root_path / filename
            if path.is_symlink():
                raise ValueError("Source files must not be symlinks")
            if path.suffix == ".json":
                paths.append(path)
    for path in sorted(paths):
        metadata = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Source JSON entries must be regular files")
        try:
            path.resolve().relative_to(source_root)
        except ValueError as error:
            raise ValueError("Source JSON entry resolves outside source root") from error
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        inventory.append(
            {
                "path": path.relative_to(source_dir).as_posix(),
                "bytes": metadata.st_size,
                "sha256": digest.hexdigest(),
            }
        )
    return inventory


def _private_write(path: Path, content: str) -> None:
    if path.is_symlink():
        raise ValueError("Output destinations must not be symlinks")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, PRIVATE_MODE)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if path.is_symlink():
            raise ValueError("Output destinations must not be symlinks")
        os.replace(temporary, path)
        os.chmod(path, PRIVATE_MODE)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


def _write_json(path: Path, value: object) -> None:
    _private_write(path, json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def _candidate_markdown(
    title: str, candidates: list[Candidate], kinds: set[str], empty_text: str
) -> str:
    lines = [
        f"# {title}",
        "",
        "Drafts only. Review source provenance before accepting, editing, or publishing anything.",
        "",
    ]
    selected = [candidate for candidate in candidates if candidate.kind in kinds]
    if not selected:
        lines.extend([empty_text, ""])
        return "\n".join(lines)
    for candidate in selected:
        lines.extend(
            [
                f"## {_markdown_safe(candidate.statement)}",
                "",
                f"- ID: {_markdown_safe(candidate.id)}",
                f"- Kind: {_markdown_safe(candidate.kind)}",
                f"- Score/confidence: {_markdown_safe(candidate.score)} / {_markdown_safe(candidate.confidence)}",
                f"- Sensitivity: {_markdown_safe(candidate.sensitivity)}",
                f"- Seen: {_markdown_safe(candidate.first_seen)} to {_markdown_safe(candidate.last_seen)}",
                f"- Status: {_markdown_safe(candidate.status)}",
                f"- Rationale: {_markdown_safe(candidate.rationale)}",
                f"- Contradiction status: {_markdown_safe(candidate.contradiction_status)}",
                "- Evidence:",
            ]
        )
        for evidence in candidate.evidence:
            lines.append(
                f"  - source {_markdown_safe(evidence.source_path)} pointer "
                f"{_markdown_safe(evidence.source_pointer)} hash "
                f"{_markdown_safe(evidence.source_sha256)}; conversation "
                f"{_markdown_safe(evidence.conversation_uuid)}, message "
                f"{_markdown_safe(evidence.message_uuid)}, date "
                f"{_markdown_safe(evidence.observed_at)}"
            )
        lines.append("")
    return "\n".join(lines)


def _write_database(
    path: Path,
    inventory: list[dict[str, Any]],
    conversations: list[Conversation],
    analysis: dict[str, Any],
    candidates: list[Candidate],
) -> None:
    if path.is_symlink():
        raise ValueError("Output destinations must not be symlinks")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.fchmod(descriptor, PRIVATE_MODE)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        connection = sqlite3.connect(temporary)
        try:
            connection.executescript(
                """
                PRAGMA foreign_keys = ON;
                PRAGMA journal_mode = MEMORY;
                PRAGMA synchronous = FULL;
                PRAGMA temp_store = MEMORY;
                CREATE TABLE sources (
                    path TEXT PRIMARY KEY,
                    bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL
                );
                CREATE TABLE conversations (
                    uuid TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL,
                    project_uuid TEXT
                );
                CREATE TABLE messages (
                    uuid TEXT PRIMARY KEY,
                    conversation_uuid TEXT NOT NULL REFERENCES conversations(uuid),
                    sender TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    parent_message_uuid TEXT,
                    visible_character_count INTEGER NOT NULL,
                    attachment_count INTEGER NOT NULL,
                    file_count INTEGER NOT NULL,
                    source_path TEXT NOT NULL,
                    source_pointer TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    parser_version TEXT NOT NULL,
                    transformations_json TEXT NOT NULL,
                    redaction_status TEXT NOT NULL
                );
                CREATE TABLE metrics (
                    section TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                CREATE TABLE candidates (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    score REAL NOT NULL,
                    confidence TEXT NOT NULL,
                    sensitivity TEXT NOT NULL,
                    first_seen TEXT,
                    last_seen TEXT,
                    contradictions_json TEXT NOT NULL,
                    contradiction_status TEXT NOT NULL,
                    status TEXT NOT NULL,
                    rationale TEXT NOT NULL
                );
                CREATE TABLE candidate_evidence (
                    candidate_id TEXT NOT NULL REFERENCES candidates(id),
                    conversation_uuid TEXT NOT NULL,
                    message_uuid TEXT NOT NULL,
                    observed_date TEXT,
                    source_path TEXT NOT NULL,
                    source_pointer TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    parser_version TEXT NOT NULL,
                    algorithm_version TEXT NOT NULL,
                    transformations_json TEXT NOT NULL,
                    redaction_status TEXT NOT NULL,
                    PRIMARY KEY (candidate_id, conversation_uuid, message_uuid)
                );
                """
            )
            connection.executemany(
                "INSERT INTO sources(path, bytes, sha256) VALUES (?, ?, ?)",
                [(item["path"], item["bytes"], item["sha256"]) for item in inventory],
            )
            for conversation in conversations:
                connection.execute(
                    """
                    INSERT INTO conversations
                    (uuid, source_kind, project_uuid)
                    VALUES (?, ?, ?)
                    """,
                    (
                        conversation.uuid,
                        conversation.source_kind,
                        conversation.project_uuid,
                    ),
                )
                connection.executemany(
                    """
                    INSERT INTO messages
                    (uuid, conversation_uuid, sender, source_kind,
                     parent_message_uuid, visible_character_count, attachment_count, file_count,
                     source_path, source_pointer, source_sha256, parser_version,
                     transformations_json, redaction_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            message.uuid,
                            conversation.uuid,
                            message.sender,
                            message.source_kind,
                            message.parent_message_uuid,
                            len(message.text),
                            message.attachment_count,
                            message.file_count,
                            message.source_path,
                            message.source_pointer,
                            message.source_sha256,
                            message.parser_version,
                            json.dumps(message.transformations),
                            message.redaction_status,
                        )
                        for message in conversation.messages
                    ],
                )
            connection.executemany(
                "INSERT INTO metrics(section, value_json) VALUES (?, ?)",
                [
                    (section, json.dumps(value, sort_keys=True, ensure_ascii=False))
                    for section, value in sorted(analysis.items())
                ],
            )
            for candidate in candidates:
                connection.execute(
                    """
                    INSERT INTO candidates
                    (id, kind, statement, score, confidence, sensitivity, first_seen,
                     last_seen, contradictions_json, contradiction_status, status, rationale)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        candidate.id,
                        candidate.kind,
                        candidate.statement,
                        candidate.score,
                        candidate.confidence,
                        candidate.sensitivity,
                        candidate.first_seen,
                        candidate.last_seen,
                        json.dumps(candidate.contradictions),
                        candidate.contradiction_status,
                        candidate.status,
                        candidate.rationale,
                    ),
                )
                connection.executemany(
                    """
                    INSERT INTO candidate_evidence
                    (candidate_id, conversation_uuid, message_uuid, observed_date,
                     source_path, source_pointer, source_sha256, parser_version,
                     algorithm_version, transformations_json, redaction_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            candidate.id,
                            evidence.conversation_uuid,
                            evidence.message_uuid,
                            evidence.observed_at,
                            evidence.source_path,
                            evidence.source_pointer,
                            evidence.source_sha256,
                            evidence.parser_version,
                            evidence.algorithm_version,
                            json.dumps(evidence.transformations),
                            evidence.redaction_status,
                        )
                        for evidence in candidate.evidence
                    ],
                )
            connection.commit()
        finally:
            connection.close()
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        if path.is_symlink():
            raise ValueError("Output destinations must not be symlinks")
        os.chmod(temporary, PRIVATE_MODE)
        os.replace(temporary, path)
        os.chmod(path, PRIVATE_MODE)
    finally:
        if temporary.exists():
            temporary.unlink()


def write_outputs(
    output_dir: Path,
    manifest: dict[str, Any],
    analysis: dict[str, Any],
    candidates: list[Candidate],
    conversations: list[Conversation],
) -> None:
    if output_dir.is_symlink():
        raise ValueError("Output directory must not be a symlink")
    output_dir.mkdir(parents=True, exist_ok=True, mode=DIRECTORY_MODE)
    os.chmod(output_dir, DIRECTORY_MODE)
    inventory = manifest["source_inventory"]
    _write_json(output_dir / "run-manifest.json", manifest)
    _write_json(output_dir / "analysis.json", analysis)
    _write_json(output_dir / "candidates.json", [candidate.to_dict() for candidate in candidates])
    _private_write(
        output_dir / "memory-candidates.md",
        _candidate_markdown(
            "Memory Candidates",
            candidates,
            {"memory"},
            "No memory drafts passed the conservative screen.",
        ),
    )
    _private_write(
        output_dir / "skill-candidates.md",
        _candidate_markdown(
            "Skill Candidates",
            candidates,
            {"skill"},
            "No repeated-request skill drafts met the threshold.",
        ),
    )
    _private_write(
        output_dir / "resources.md",
        _candidate_markdown(
            "Resources and Tools",
            candidates,
            {"resource", "tool"},
            "No resource or repeated-tool drafts were found.",
        ),
    )
    _private_write(
        output_dir / "open-loops.md",
        _candidate_markdown(
            "Ideas and Open Loops",
            candidates,
            {"idea"},
            "No screened open-loop drafts were found.",
        ),
    )
    _write_database(
        output_dir / "boneyard-knowledge.sqlite3",
        inventory,
        conversations,
        analysis,
        candidates,
    )
