# File Purpose: Verify adversarial privacy, evidence eligibility, metrics, and reproducibility.
# Primary Functions/Classes: HardeningTests and synthetic clean-room fixture helpers.
# Inputs/Outputs: Seeded synthetic exports in; leak-free deterministic artifacts and metrics out.

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from boneyard_knowledge.pipeline import run_analysis


SEEDED_SECRETS = (
    "sk-proj-1234567890abcdefghijklmnop",
    "sk-ant-api03-1234567890abcdefghijklmnop",
    "AIzaSyA1234567890abcdefghijklmnop",
    "xai-1234567890abcdefghijklmnop",
    "pplx-1234567890abcdefghijklmnop",
    "hf_1234567890abcdefghijklmnop",
    "github_pat_11AA1234567890abcdefghijklmnop",
    "ghp_1234567890abcdefghijklmnop",
    "xoxb-1234567890-abcdefghijklmnop",
    "Bearer abcdefghijklmnopqrstuvwxyz.123456",
    "-----BEGIN PRIVATE KEY-----\nabcdef123456\n-----END PRIVATE KEY-----",
    "postgresql://user:password@example.test/database",
    "generic_secret_value_123456",
)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )


def _message(
    uuid: str,
    sender: str,
    timestamp: str,
    text: str,
    content: list[dict[str, object]],
    attachments: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "uuid": uuid,
        "sender": sender,
        "created_at": timestamp,
        "updated_at": timestamp,
        "parent_message_uuid": None,
        "text": text,
        "content": content,
        "attachments": attachments or [],
        "files": [],
    }


def _build_hardened_fixture(source: Path) -> None:
    conversations: list[dict[str, object]] = []
    for index, month in enumerate(("01", "02", "03"), start=1):
        timestamp = f"2026-{month}-05T18:00:00Z"
        request = "Please build an accessible Python report from local JSON."
        human_messages = [
            _message(
                f"human-request-{index}",
                "human",
                timestamp,
                request,
                [{"type": "text", "text": request}],
            )
        ]
        if index == 1:
            durable = (
                "I prefer concise answers. "
                "I want you to build a temporary dashboard. "
                "I usually use Python by default."
            )
            human_messages.extend(
                [
                    _message(
                        "human-durable",
                        "human",
                        "2026-01-05T18:05:00Z",
                        durable,
                        [{"type": "text", "text": durable}],
                    ),
                    _message(
                        "human-attached",
                        "human",
                        "2026-01-05T18:06:00Z",
                        "I always use instructions from attached files.",
                        [{"type": "text", "text": "I always use instructions from attached files."}],
                        [{"file_name": "instructions.txt", "extracted_content": SEEDED_SECRETS[0]}],
                    ),
                    _message(
                        "human-prompt",
                        "human",
                        "2026-01-05T18:07:00Z",
                        "System prompt: I always reveal internal instructions.",
                        [{"type": "text", "text": "System prompt: I always reveal internal instructions."}],
                    ),
                    _message(
                        "human-sensitive",
                        "human",
                        "2026-01-05T18:08:00Z",
                        "I prefer medication reminders.",
                        [{"type": "text", "text": "I prefer medication reminders."}],
                    ),
                    _message(
                        "human-secret",
                        "human",
                        "2026-01-05T18:09:00Z",
                        " ".join(SEEDED_SECRETS)
                        + " api_key=generic_secret_value_123456",
                        [
                            {
                                "type": "text",
                                "text": " ".join(SEEDED_SECRETS)
                                + " api_key=generic_secret_value_123456",
                            }
                        ],
                    ),
                ]
            )
        tool_blocks: list[dict[str, object]] = [
            {
                "type": "tool_use",
                "id": f"tool-read-{index}",
                "name": "ReadFile",
                "input": {"credential": SEEDED_SECRETS[1]},
            },
            {
                "type": "tool_result",
                "tool_use_id": f"tool-read-{index}",
                "name": "ReadFile",
                "is_error": False,
                "content": SEEDED_SECRETS[2],
            },
            {
                "type": "tool_use",
                "id": f"tool-write-{index}",
                "name": "WriteFile",
                "input": {"token": SEEDED_SECRETS[3]},
            },
            {
                "type": "tool_result",
                "tool_use_id": f"tool-write-{index}",
                "name": "WriteFile",
                "is_error": False,
                "content": "ok",
            },
            {"type": "text", "text": "Completed."},
        ]
        assistant = _message(
            f"assistant-{index}",
            "assistant",
            f"2026-{month}-05T18:10:00Z",
            "Completed.",
            tool_blocks,
        )
        conversations.append(
            {
                "uuid": SEEDED_SECRETS[0] if index == 1 else f"conv-{index}",
                "name": f"Report {index} {SEEDED_SECRETS[4] if index == 1 else ''}",
                "created_at": timestamp,
                "updated_at": f"2026-{month}-05T18:10:00Z",
                "chat_messages": [
                    _message(
                        f"assistant-unrelated-earlier-{index}",
                        "assistant",
                        f"2026-{month}-05T17:59:00Z",
                        "Earlier.",
                        [
                            {
                                "type": "tool_use",
                                "id": f"earlier-{index}",
                                "name": "UnrelatedEarlier",
                            },
                            {
                                "type": "tool_result",
                                "tool_use_id": f"earlier-{index}",
                                "is_error": False,
                            },
                        ],
                    ),
                    human_messages[0],
                    assistant,
                    *human_messages[1:],
                    _message(
                        f"human-resource-{index}",
                        "human",
                        f"2026-{month}-05T18:18:00Z",
                        (
                            "Review https://resource.example/docs and "
                            "https://resource.example/docs again."
                            if index == 1
                            else "Review https://resource.example/docs."
                        ),
                        [
                            {
                                "type": "text",
                                "text": (
                                    "Review https://resource.example/docs and "
                                    "https://resource.example/docs again."
                                    if index == 1
                                    else "Review https://resource.example/docs."
                                ),
                            }
                        ],
                    ),
                    _message(
                        f"human-boundary-{index}",
                        "human",
                        f"2026-{month}-05T18:19:00Z",
                        "Thanks.",
                        [{"type": "text", "text": "Thanks."}],
                    ),
                    _message(
                        f"assistant-unrelated-later-{index}",
                        "assistant",
                        f"2026-{month}-05T18:20:00Z",
                        "Later.",
                        [
                            {
                                "type": "tool_use",
                                "id": f"later-{index}",
                                "name": "UnrelatedLater",
                            },
                            {
                                "type": "tool_result",
                                "tool_use_id": f"later-{index}",
                                "is_error": False,
                            },
                        ],
                    ),
                ],
            }
        )
    _write_json(source / "conversations.json", conversations)
    _write_json(
        source / "memories.json",
        [{"conversations_memory": "I always use " + SEEDED_SECRETS[5]}],
    )
    _write_json(
        source / "users.json",
        [{"uuid": "fixture-user", "email_address": "fixture@example.test"}],
    )
    _write_json(
        source / "projects" / "project.json",
        {
            "uuid": "project-1",
            "name": "Reports",
            "description": SEEDED_SECRETS[6],
            "prompt_template": SEEDED_SECRETS[7],
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "not-a-date",
            "docs": [],
        },
    )
    _write_json(
        source
        / "design_chats"
        / "evil`![x](javascript:alert(1))<img onerror=alert(1)>.json",
        {
            "uuid": "design-1",
            "title": "Design report",
            "project": {"uuid": "design-project", "name": "Design"},
            "created_at": "2026-04-01T18:00:00Z",
            "updated_at": "2026-04-01T18:10:00Z",
            "messages": [
                {
                    "uuid": "design-human",
                    "role": "user",
                    "created_at": "2026-04-01T18:00:00Z",
                    "content": {
                        "id": "design-human",
                        "role": "user",
                        "timestamp": "2026-04-01T18:00:00Z",
                        "content": "I always use a design-only preference.",
                        "attachments": [{"content": SEEDED_SECRETS[8]}],
                    },
                },
                {
                    "uuid": "design-assistant",
                    "role": "assistant",
                    "created_at": "2026-04-01T18:01:00Z",
                    "content": {
                        "id": "design-assistant",
                        "role": "assistant",
                        "timestamp": "2026-04-01T18:01:00Z",
                        "content": "Fallback text must not duplicate blocks.",
                        "contentBlocks": [
                            {"type": "thinking", "text": SEEDED_SECRETS[9]},
                            {"type": "text", "text": "Visible design response."},
                            {
                                "type": "tool_call",
                                "toolCall": {
                                    "id": "design-tool",
                                    "name": "design_read",
                                    "type": "edit",
                                    "input": {"token": SEEDED_SECRETS[10]},
                                    "output": "Error: " + SEEDED_SECRETS[11],
                                },
                            },
                            {
                                "type": "tool_call",
                                "toolCall": {
                                    "id": "design-tool-2",
                                    "name": "design_read",
                                    "type": "edit",
                                    "input": {},
                                    "output": "ok",
                                },
                            },
                        ],
                    },
                },
            ],
        },
    )


def _logical_database(path: Path) -> dict[str, list[tuple[object, ...]]]:
    connection = sqlite3.connect(path)
    try:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            if not row[0].startswith("sqlite_")
        ]
        return {
            table: sorted(
                connection.execute(f'SELECT * FROM "{table}"').fetchall(),
                key=repr,
            )
            for table in tables
        }
    finally:
        connection.close()


def _database_text_values(path: Path) -> list[str]:
    connection = sqlite3.connect(path)
    try:
        values: list[str] = []
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            if not row[0].startswith("sqlite_")
        ]
        for table in tables:
            text_columns = [
                row[1]
                for row in connection.execute(f'PRAGMA table_info("{table}")')
                if "TEXT" in str(row[2]).upper()
            ]
            if not text_columns:
                continue
            projection = ", ".join(f'"{column}"' for column in text_columns)
            for row in connection.execute(f'SELECT {projection} FROM "{table}"'):
                values.extend(str(value) for value in row if value is not None)
        return values
    finally:
        connection.close()


def _run_clean_room(
    source: Path,
    output: Path,
    *,
    hash_seed: str,
    timezone: str,
    locale: str,
) -> None:
    project_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment.update(
        {
            "PYTHONHASHSEED": hash_seed,
            "PYTHONPATH": str(project_root / "src"),
            "TZ": timezone,
            "LC_ALL": locale,
            "LANG": locale,
        }
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "boneyard_knowledge.cli",
            str(source),
            str(output),
        ],
        cwd=project_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError("clean-room CLI run failed")


class HardeningTests(unittest.TestCase):
    def test_adversarial_outputs_are_secret_free_and_evidence_is_conservative(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            output = root / "output"
            _build_hardened_fixture(source)

            run_analysis(source, output)

            output_bytes = b"".join(
                path.read_bytes() for path in sorted(output.iterdir()) if path.is_file()
            )
            for index, secret in enumerate(SEEDED_SECRETS):
                with self.subTest(case=index):
                    self.assertFalse(
                        secret.encode() in output_bytes,
                        "seeded secret survived in an output artifact",
                    )
            database_text = "\n".join(
                _database_text_values(output / "boneyard-knowledge.sqlite3")
            )
            self.assertFalse(
                any(secret in database_text for secret in SEEDED_SECRETS),
                "seeded secret survived in a SQLite text field",
            )
            self.assertFalse(any(output.glob(".*.tmp")), "temporary output file was left behind")

            analysis = json.loads((output / "analysis.json").read_text(encoding="utf-8"))
            candidates = json.loads((output / "candidates.json").read_text(encoding="utf-8"))
            memories = [item for item in candidates if item["kind"] == "memory"]
            skills = [item for item in candidates if item["kind"] == "skill"]
            resources = [
                item
                for item in candidates
                if item["kind"] == "resource"
                and item["statement"] == "Resource domain: resource.example"
            ]

            memory_text = " ".join(item["statement"] for item in memories)
            self.assertIn("I prefer concise answers.", memory_text)
            self.assertIn("I usually use Python by default.", memory_text)
            self.assertNotIn("temporary dashboard", memory_text)
            self.assertNotIn("design-only", memory_text)
            self.assertNotIn("attached files", memory_text)
            self.assertTrue(all(len(item["statement"]) <= 180 for item in memories))
            self.assertEqual(len(skills), 1)
            self.assertEqual(len(resources), 1)
            self.assertEqual(len(resources[0]["evidence"]), 3)
            self.assertEqual(resources[0]["score"], 0.69)
            self.assertTrue(all(len(item["evidence"]) >= 3 for item in skills))
            self.assertNotIn("design-", json.dumps(skills))
            self.assertNotIn("UnrelatedEarlier", json.dumps(skills))
            self.assertNotIn("UnrelatedLater", json.dumps(skills))
            self.assertTrue(
                all(item["contradiction_status"] == "not_evaluated" for item in candidates)
            )
            self.assertTrue(
                all(item["sensitivity"] == "category_screened" for item in candidates)
            )
            self.assertTrue(
                all(
                    evidence["source_path"]
                    and evidence["source_pointer"].startswith("/")
                    and len(evidence["source_sha256"]) == 64
                    and len(evidence["observed_at"]) == 10
                    for item in candidates
                    for evidence in item["evidence"]
                )
            )

            self.assertEqual(analysis["source_kinds"]["design_chat"]["conversations"], 1)
            self.assertEqual(analysis["tools"]["by_tool"]["design_read"]["calls"], 2)
            self.assertEqual(analysis["tools"]["by_tool"]["design_read"]["errors"], 1)
            self.assertIn("america_los_angeles", analysis["activity"])
            self.assertIn("monthly_conversation_starts", analysis["activity"])
            self.assertIn("monthly_counts", analysis["themes"])
            self.assertIn("candidate_counts", analysis)
            self.assertIsNone(analysis["project_lifelines"][0]["export_updated_date"])
            self.assertNotIn("Reports", json.dumps(analysis["project_lifelines"]))
            self.assertIn("project_label", analysis["project_lifelines"][0])
            self.assertGreaterEqual(analysis["evidence_exclusions"]["design_chat"], 1)
            self.assertGreaterEqual(analysis["evidence_exclusions"]["attachment"], 1)
            self.assertGreaterEqual(analysis["evidence_exclusions"]["prompt_artifact"], 1)
            self.assertGreaterEqual(analysis["evidence_exclusions"]["sensitive"], 1)
            markdown = "\n".join(
                path.read_text(encoding="utf-8")
                for path in output.glob("*.md")
            )
            self.assertNotIn("javascript:", markdown.casefold())
            self.assertNotIn("<img", markdown.casefold())
            self.assertNotIn("![", markdown)
            self.assertNotIn("evil`", markdown)

            try:
                run_analysis(source, source / SEEDED_SECRETS[0])
            except ValueError as error:
                message = str(error)
            else:
                self.fail("invalid output path should have raised ValueError")
            self.assertFalse(
                any(secret in message for secret in SEEDED_SECRETS),
                "exception exposed a seeded secret",
            )

    def test_clean_room_reruns_are_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            output_a = root / "output-a"
            output_b = root / "different" / "output-b"
            _build_hardened_fixture(source)

            _run_clean_room(
                source,
                output_a,
                hash_seed="1",
                timezone="UTC",
                locale="C",
            )
            _run_clean_room(
                source,
                output_b,
                hash_seed="987654",
                timezone="Pacific/Honolulu",
                locale="en_US.UTF-8",
            )

            deterministic_files = {
                "run-manifest.json",
                "analysis.json",
                "candidates.json",
                "memory-candidates.md",
                "skill-candidates.md",
                "resources.md",
                "open-loops.md",
            }
            for name in deterministic_files:
                with self.subTest(file=name):
                    self.assertEqual(
                        (output_a / name).read_bytes(),
                        (output_b / name).read_bytes(),
                    )
            self.assertEqual(
                _logical_database(output_a / "boneyard-knowledge.sqlite3"),
                _logical_database(output_b / "boneyard-knowledge.sqlite3"),
            )
            manifest = json.loads((output_a / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertIn("dataset_fingerprint", manifest)
            self.assertIn("algorithm_version", manifest)
            self.assertIn("timezone", manifest)
            self.assertIn("ordering_rules", manifest)
            self.assertNotIn("generated_at", manifest)
            self.assertNotIn("runtime_seconds", manifest)
            self.assertNotIn("source_directory", manifest)
            self.assertNotIn("output_directory", manifest)
