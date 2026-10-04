# Changelog

All notable changes to Boneyard are documented here.

## [0.2.0] — 2026-07-11

### Changed

- Bounded skill evidence to successful tools in the following assistant task window.
- Deduplicated resource scoring by source message.
- Added source paths, hashes, JSON pointers, parser versions, transformations, and redaction status to evidence.
- Replaced raw record identifiers with deterministic pseudonyms and reduced evidence timestamps to dates.
- Marked contradiction analysis explicitly as `not_evaluated`.
- Expanded Canvas semantics, chart-data parity, source captions, responsiveness, and category-screening disclosures.

### Security

- Reject source and output symlinks.
- Create output directories as `0700` and files as `0600`, including unpredictable exclusive temporary files.
- Prevent hidden structured message content from reappearing through top-level fallback text.
- Expand screening for authenticated URLs, JWTs, common PII forms, all HTML tags, inline handlers, dangerous URL schemes, home paths, and suspicious encoded blobs.
- Markdown-escape candidate and provenance-controlled fields.
- Pseudonymize project labels and reduce project-lifeline timestamps to dates.

### Verification

- Sixteen synthetic tests pass.
- Full archive rerun preserves all 12 source JSON hashes.
- JSON, Markdown, SQLite text, and temporary-file canary scans report zero matches.

## [0.1.0] — 2026-07-11

### Added

- Local-only Python CLI for Claude export analysis.
- Immutable source inventory with SHA-256 verification.
- Canonical parsing for standard conversations, projects, memories, users, and nested design chats.
- Deterministic temporal, theme, tool, resource, workflow, project, and data-quality metrics.
- Provider credential, generic secret, bearer token, private-key, connection-string, email, and phone screening.
- Evidence-linked draft candidates for memories, skills, resources, tools, ideas, and possible open work.
- Private JSON, Markdown, and SQLite outputs with owner-only permissions.
- Interactive Cursor Canvas covering activity, themes, tools, loops, candidate drafts, and methodological limits.
- Synthetic integration, privacy, evidence-eligibility, nested-parser, and clean-room reproducibility tests.

### Safety

- Generated memories, assistant statements, attachments, project prompts, design-chat instructions, and sensitive categories cannot corroborate memory or skill drafts.
- Candidate drafts are never installed or activated automatically.
- Archive files and generated outputs are excluded from source control.
