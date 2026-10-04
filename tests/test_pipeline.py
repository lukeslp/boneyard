# File Purpose: Exercise the complete archive-mining pipeline with synthetic exports.
# Primary Functions/Classes: Synthetic fixture writer and end-to-end output assertions.
# Inputs/Outputs: Temporary Claude-style JSON files in; JSON, Markdown, and SQLite outputs out.

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from boneyard_knowledge.pipeline import run_analysis


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _build_fixture(source: Path) -> None:
    repeated_request = (
        "Please build an accessible Python report from local JSON. Save this workflow."
    )
    conversations = [
        {
            "uuid": "conv-1",
            "name": "Local report api_key=sk-abc123XYZ987",
            "created_at": "2026-01-05T10:00:00Z",
            "updated_at": "2026-01-05T10:20:00Z",
            "account": {"uuid": "account-1"},
            "chat_messages": [
                {
                    "uuid": "human-1",
                    "sender": "human",
                    "created_at": "2026-01-05T10:00:00Z",
                    "parent_message_uuid": None,
                    "text": repeated_request,
                    "content": [{"type": "text", "text": repeated_request}],
                    "attachments": [
                        {
                            "file_name": "sample.txt",
                            "file_type": "text/plain",
                            "file_size": 10,
                            "extracted_content": "fixture only",
                        }
                    ],
                    "files": [],
                },
                {
                    "uuid": "assistant-1",
                    "sender": "assistant",
                    "created_at": "2026-01-05T10:02:00Z",
                    "parent_message_uuid": "human-1",
                    "text": "Done.",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "tool-1",
                            "name": "ReadFile",
                            "input": {"path": "/tmp/example"},
                        },
                        {
                            "type": "tool_result",
                            "tool_use_id": "tool-1",
                            "name": "ReadFile",
                            "is_error": False,
                            "content": "secret result must not become evidence",
                        },
                        {
                            "type": "tool_use",
                            "id": "tool-1b",
                            "name": "ReadFile",
                            "input": {"path": "/tmp/another"},
                        },
                        {
                            "type": "tool_result",
                            "tool_use_id": "tool-1b",
                            "name": "ReadFile",
                            "is_error": False,
                        },
                        {"type": "text", "text": "Done."},
                    ],
                    "attachments": [],
                    "files": [],
                },
                {
                    "uuid": "human-2",
                    "sender": "human",
                    "created_at": "2026-01-05T10:20:00Z",
                    "parent_message_uuid": "assistant-1",
                    "text": "I prefer complete runnable Python examples.",
                    "content": [
                        {"type": "text", "text": "I prefer complete runnable Python examples."}
                    ],
                    "attachments": [],
                    "files": [],
                },
            ],
        },
        {
            "uuid": "conv-2",
            "name": "Another report",
            "created_at": "2026-02-09T12:00:00Z",
            "updated_at": "2026-02-09T12:08:00Z",
            "account": {"uuid": "account-1"},
            "chat_messages": [
                {
                    "uuid": "human-3",
                    "sender": "human",
                    "created_at": "2026-02-09T12:00:00Z",
                    "parent_message_uuid": None,
                    "text": repeated_request,
                    "content": [{"type": "text", "text": repeated_request}],
                    "attachments": [],
                    "files": [],
                },
                {
                    "uuid": "assistant-2",
                    "sender": "assistant",
                    "created_at": "2026-02-09T12:01:00Z",
                    "parent_message_uuid": "human-3",
                    "text": "Done.",
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "ReadFile",
                            "input": {"path": "/tmp/example"},
                        },
                        {
                            "type": "tool_result",
                            "name": "ReadFile",
                            "is_error": False,
                        },
                        {"type": "text", "text": "Done."},
                    ],
                    "attachments": [],
                    "files": [],
                },
                {
                    "uuid": "human-4",
                    "sender": "human",
                    "created_at": "2026-02-09T12:08:00Z",
                    "parent_message_uuid": "assistant-2",
                    "text": "I should revisit https://www.Example.com/docs later.",
                    "content": [
                        {
                            "type": "text",
                            "text": "I should revisit https://www.Example.com/docs later.",
                        }
                    ],
                    "attachments": [],
                    "files": [],
                },
            ],
        },
    ]
    _write_json(source / "conversations.json", conversations)
    _write_json(
        source / "memories.json",
        [{"account_uuid": "account-1", "conversations_memory": "Generated summary."}],
    )
    _write_json(
        source / "users.json",
        [{"uuid": "account-1", "full_name": "Fixture User", "email_address": "fixture@example.test"}],
    )
    _write_json(
        source / "projects" / "project-1.json",
        {
            "uuid": "project-1",
            "name": "Local report",
            "description": "",
            "prompt_template": "System prompt excluded.",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-02-01T00:00:00Z",
            "docs": [],
        },
    )
    _write_json(
        source / "design_chats" / "design-1.json",
        {
            "uuid": "design-1",
            "title": "Report design",
            "project": {"uuid": "design-project", "name": "Design"},
            "created_at": "2026-02-10T00:00:00Z",
            "updated_at": "2026-02-10T00:05:00Z",
            "messages": [
                {
                    "uuid": "design-human",
                    "role": "user",
                    "created_at": "2026-02-10T00:00:00Z",
                    "content": "Please create a readable report.",
                }
            ],
        },
    )


class PipelineTests(unittest.TestCase):
    def test_source_and_output_symlinks_are_rejected(self) -> None:
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks are unavailable")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            _build_fixture(source)
            source_link = root / "source-link"
            source_link.symlink_to(source, target_is_directory=True)
            with self.assertRaises(ValueError):
                run_analysis(source_link, root / "output")

            linked_file = source / "linked.json"
            linked_file.symlink_to(source / "users.json")
            with self.assertRaises(ValueError):
                run_analysis(source, root / "output")
            linked_file.unlink()

            output_target = root / "output-target"
            output_target.mkdir()
            output_link = root / "output-link"
            output_link.symlink_to(output_target, target_is_directory=True)
            with self.assertRaises(ValueError):
                run_analysis(source, output_link)

    def test_pipeline_generates_private_reviewable_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            output = root / "output"
            _build_fixture(source)

            result = run_analysis(source, output)

            expected = {
                "run-manifest.json",
                "analysis.json",
                "candidates.json",
                "memory-candidates.md",
                "skill-candidates.md",
                "resources.md",
                "open-loops.md",
                "boneyard-knowledge.sqlite3",
            }
            self.assertEqual(expected, {path.name for path in output.iterdir()})
            self.assertEqual(result["conversation_count"], 3)

            manifest = json.loads((output / "run-manifest.json").read_text(encoding="utf-8"))
            analysis = json.loads((output / "analysis.json").read_text(encoding="utf-8"))
            candidates = json.loads((output / "candidates.json").read_text(encoding="utf-8"))

            self.assertEqual(len(manifest["source_inventory"]), 5)
            self.assertTrue(all(len(item["sha256"]) == 64 for item in manifest["source_inventory"]))
            self.assertEqual(analysis["activity"]["monthly"]["2026-01"], 2)
            self.assertEqual(analysis["activity"]["monthly"]["2026-02"], 3)
            self.assertEqual(analysis["content_counts"]["attachments"], 1)
            self.assertEqual(analysis["tools"]["calls"], 3)
            self.assertEqual(analysis["tools"]["successes"], 3)
            self.assertEqual(analysis["tools"]["errors"], 0)
            self.assertEqual(analysis["resources"]["domains"]["example.com"], 1)
            self.assertTrue(all(candidate["status"] == "draft" for candidate in candidates))
            self.assertTrue(any(candidate["kind"] == "memory" for candidate in candidates))
            self.assertTrue(any(candidate["kind"] == "skill" for candidate in candidates))
            self.assertTrue(
                all("Generated summary" not in candidate["statement"] for candidate in candidates)
            )
            self.assertEqual((output / "candidates.json").stat().st_mode & 0o077, 0)
            self.assertEqual(output.stat().st_mode & 0o077, 0)

            connection = sqlite3.connect(output / "boneyard-knowledge.sqlite3")
            try:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0],
                    3,
                )
                self.assertGreaterEqual(
                    connection.execute("SELECT COUNT(*) FROM candidates").fetchone()[0],
                    2,
                )
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(conversations)")
                }
                self.assertNotIn("name", columns)
            finally:
                connection.close()
