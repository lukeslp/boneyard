# Changelog

All notable changes to Boneyard are documented here.

## [Unreleased]

### Documentation

- Describe the shipped CLI, Python 3.12+ requirement, and extracted `conversations.json` input layout.
- Remove badges and the author footer, correct Canvas claims, and remove unverifiable full-archive baseline claims.

### CI

- Add a workflow for the existing synthetic tests with read-only repository permissions and no secrets or dependency installation.

## [0.2.0] - 2026-07-11

### Changed

- Bounded skill evidence to successful tools in the following assistant task window.
- Deduplicated resource scoring by source message.
- Added source paths, hashes, JSON pointers, parser versions, transformations, and redaction status to evidence.
- Replaced raw record identifiers with deterministic pseudonyms and reduced evidence timestamps to dates.
- Marked contradiction analysis explicitly as `not_evaluated`.

### Security

- Reject source and output symlinks.
- Create output directories as `0700` and files as `0600`, including unpredictable exclusive temporary files.
- Prevent hidden structured message content from reappearing through top-level fallback text.
- Expand screening for authenticated URLs, JWTs, common PII forms, all HTML tags, inline handlers, dangerous URL schemes, home paths, and suspicious encoded blobs.
- Markdown-escape candidate and provenance-controlled fields.
- Pseudonymize project labels and reduce project-lifeline timestamps to dates.

### Verification

- The 16 synthetic tests cover privacy canaries, source-hash revalidation, evidence eligibility, pipeline output, and reproducibility.
- No real archive or baseline artifacts are tracked; full-archive verification is outside this source-only repository.

## [0.1.0] - 2026-07-11

### Added

- Local-only Python CLI for Claude export analysis.
- Immutable source inventory with SHA-256 verification.
- Canonical parsing for standard conversations, projects, memories, users, and nested design chats.
- Deterministic temporal, theme, tool, resource, workflow, project, and data-quality metrics.
- Provider credential, generic secret, bearer token, private-key, connection-string, email, and phone screening.
- Evidence-linked draft candidates for memories, skills, resources, tools, ideas, and possible open work.
- Private JSON, Markdown, and SQLite outputs with owner-only permissions.
- Synthetic integration, privacy, evidence-eligibility, nested-parser, and clean-room reproducibility tests.

### Safety

- Generated memories, assistant statements, attachments, project prompts, design-chat instructions, and sensitive categories cannot corroborate memory or skill drafts.
- Candidate drafts are never installed or activated automatically.
- Archive files and generated outputs are excluded from source control.
