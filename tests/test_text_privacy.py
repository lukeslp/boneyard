# File Purpose: Verify canonical visible-text extraction and privacy screening.
# Primary Functions/Classes: Tests for canonicalize_message, redact_text, and screen_candidate.
# Inputs/Outputs: Synthetic message dictionaries in; canonical or screened text assertions out.

import unittest
from datetime import UTC

from boneyard_knowledge.parser import (
    _design_text,
    _tool_events,
    canonicalize_message,
    parse_timestamp,
)
from boneyard_knowledge.privacy import contains_secret, redact_text, screen_candidate


class TextPrivacyTests(unittest.TestCase):
    def test_design_blocks_never_fall_back_when_present(self) -> None:
        hidden = {
            "content": "Hidden fallback.",
            "contentBlocks": [{"type": "thinking", "text": "hidden"}],
        }
        empty_visible = {
            "content": "Empty visible fallback.",
            "contentBlocks": [{"type": "text", "text": ""}],
        }
        self.assertEqual(_design_text(hidden), "")
        self.assertEqual(_design_text(empty_visible), "")

    def test_naive_timestamps_are_interpreted_as_utc(self) -> None:
        parsed = parse_timestamp("2026-01-05T10:00:00")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.tzinfo, UTC)
        self.assertEqual(parsed.isoformat(), "2026-01-05T10:00:00+00:00")

    def test_hidden_only_structured_content_never_falls_back_to_text(self) -> None:
        message = {
            "text": "Canary must remain hidden.",
            "content": [{"type": "thinking", "thinking": "hidden"}],
        }
        self.assertEqual(canonicalize_message(message), "")

    def test_empty_visible_block_allows_top_level_text_fallback(self) -> None:
        message = {
            "text": "Visible top-level fallback.",
            "content": [{"type": "text", "text": "", "hidden": False}],
        }
        self.assertEqual(canonicalize_message(message), "Visible top-level fallback.")

    def test_nonvisible_blocks_do_not_allow_top_level_text_fallback(self) -> None:
        message = {
            "text": "Must remain hidden.",
            "content": [
                {"type": "thinking", "thinking": "hidden"},
                {"type": "token_budget", "remaining": 1},
            ],
        }
        self.assertEqual(canonicalize_message(message), "")

    def test_tool_results_match_pseudonymized_ids_before_fallback(self) -> None:
        message = {
            "content": [
                {"type": "tool_use", "id": "call-a", "name": "Alpha"},
                {"type": "tool_use", "id": "call-b", "name": "Beta"},
                {
                    "type": "tool_result",
                    "tool_use_id": "call-b",
                    "is_error": True,
                },
                {"type": "tool_result", "is_error": False},
            ]
        }

        events = _tool_events(message, None)

        self.assertEqual([(event.name, event.is_error) for event in events], [
            ("Alpha", False),
            ("Beta", True),
        ])
        self.assertNotEqual(events[0].tool_use_id, "call-a")
        self.assertNotEqual(events[1].tool_use_id, "call-b")

    def test_provider_and_structural_secrets_are_detected_and_redacted(self) -> None:
        seeded = [
            "sk-proj-1234567890abcdefghijklmnop",
            "sk-ant-api03-1234567890abcdefghijklmnop",
            "AIzaSyA1234567890abcdefghijklmnop",
            "xai-1234567890abcdefghijklmnop",
            "pplx-1234567890abcdefghijklmnop",
            "hf_1234567890abcdefghijklmnop",
            "hf_1234567890",
            "github_pat_11AA1234567890abcdefghijklmnop",
            "ghp_1234567890abcdefghijklmnop",
            "xoxb-1234567890-abcdefghijklmnop",
            "Authorization: Bearer abcdefghijklmnopqrstuvwxyz.123456",
            "-----BEGIN PRIVATE KEY-----\nabcdef123456\n-----END PRIVATE KEY-----",
            "postgresql://user:password@example.test/database",
            "client_secret='abcdefghijklmnop'",
        ]

        for index, secret in enumerate(seeded):
            with self.subTest(case=index):
                self.assertTrue(contains_secret(secret), "secret form was not detected")
                redacted = redact_text(secret)
                self.assertFalse(secret in redacted, "secret form survived redaction")

    def test_canonical_text_does_not_double_count_message_and_content(self) -> None:
        message = {
            "text": "Please build the local tool.",
            "content": [{"type": "text", "text": "Please build the local tool."}],
        }

        self.assertEqual(canonicalize_message(message), "Please build the local tool.")

    def test_canonical_text_excludes_hidden_and_nonvisible_blocks(self) -> None:
        message = {
            "text": "",
            "content": [
                {"type": "thinking", "thinking": "private chain"},
                {"type": "token_budget", "remaining": 42},
                {"type": "flag", "flag": "safety"},
                {"type": "text", "text": "Visible answer."},
                {"type": "text", "text": "Hidden text.", "hidden": True},
            ],
        }

        self.assertEqual(canonicalize_message(message), "Visible answer.")

    def test_redaction_removes_email_phone_and_token_values(self) -> None:
        text = "Email me at person@example.com or +1 (805) 555-0101; api_key=sk-abc123XYZ987."

        redacted = redact_text(text)

        self.assertNotIn("person@example.com", redacted)
        self.assertNotIn("555-0101", redacted)
        self.assertNotIn("sk-abc123XYZ987", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)
        self.assertIn("[REDACTED_PHONE]", redacted)
        self.assertIn("[REDACTED_SECRET]", redacted)

    def test_screening_rejects_sensitive_and_credential_candidates(self) -> None:
        self.assertFalse(screen_candidate("My diagnosis and medication are private.").allowed)
        self.assertFalse(screen_candidate("My bank account balance is 100.").allowed)
        self.assertFalse(screen_candidate("api_key=sk-abc123XYZ987").allowed)
        self.assertTrue(screen_candidate("I prefer complete runnable Python examples.").allowed)

    def test_active_content_and_personal_identifiers_are_neutralized(self) -> None:
        canaries = [
            "123-45-6789",
            "123 Main Street",
            "eyJabcdefghijk.eyJabcdefghijk.signature123",
            "https://user:password@example.test/private",
            "/Users/private/Documents/file.txt",
            "<script>alert(1)</script>",
            "<img src=x onerror=alert(1)>",
            "<svg onload='alert(1)'></svg>",
            "<meta http-equiv=refresh>",
            "onmouseover=alert(1)",
            "javascript:alert(1)",
            "[click](https://example.test/path)",
        ]
        for index, canary in enumerate(canaries):
            with self.subTest(case=index):
                screened = screen_candidate(canary)
                self.assertFalse(screened.allowed)
                self.assertNotIn(canary, screened.redacted_text)
