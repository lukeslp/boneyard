# Boneyard Project Plan

## Objective

Build a local-only Python CLI that analyzes sensitive personal archives while preserving source integrity, minimizing exposure, and producing evidence-backed outputs that Luke Steuber can review manually.

## Non-negotiable principles

1. **Local only:** Archive content must not be transmitted over a network. Core analysis must not depend on remote services.
2. **Immutable originals:** Source archives are read-only inputs. All normalization, extraction, indexing, and reporting happens in separate working or output locations.
3. **Sensitive by default:** Assume archives may contain plaintext credentials, tokens, private correspondence, and identifying information.
4. **Minimal disclosure:** Logs, tests, reports, examples, and repository files must not contain secret values, private excerpts, or raw identifiers.
5. **Traceable findings:** Every claim must link to provenance and minimized evidence, with observation separated from interpretation.
6. **Manual adoption:** Candidate drafts are review artifacts. The tool must never install, execute, or activate them automatically.
7. **Accessible results:** Reports and visualizations must support assistive technology and remain understandable without visual styling.

## Current architecture

The repository now has an implemented local analysis package:

```text
CLI and policy validation
        |
read-only standard/design export parsers
        |
deterministic parsing and normalization
        |
privacy screening + aggregate analysis
        |
evidence-linked draft generation
        |
private JSON / Markdown / SQLite + Canvas
```

The package lives under `src/boneyard_knowledge/`. It uses only the Python standard library, has no networking imports or runtime model dependency, and is intended for an offline or network-restricted environment. The source export is inventoried and hashed before parsing, then re-hashed before any output is written.

## Output contract

Generated artifacts live under the explicit, untracked `analysis-output/` directory:

- `run-manifest.json`
- `analysis.json`
- `candidates.json`
- `memory-candidates.md`
- `skill-candidates.md`
- `resources.md`
- `open-loops.md`
- `boneyard-knowledge.sqlite3`

Outputs must identify the tool version, invocation options, transformations, confidence, and redaction decisions. They must not overwrite inputs or imply that derived material is original evidence.

## Evidence rules

- Fingerprint inventoried source JSON files without embedding their contents in metadata.
- Use stable local references instead of raw personal identifiers.
- Quote only the minimum text necessary to support a finding.
- Record redactions and transformations explicitly.
- Mark inference, uncertainty, and parser limitations.
- Keep an append-only run record or equivalent reproducible manifest.
- Test provenance behavior with synthetic, non-sensitive fixtures.

## Accessibility and visualization goals

- Semantic headings, landmarks, tables, and labels in generated reports.
- Full keyboard operation and logical focus order for interactive views.
- Screen-reader names and text alternatives for every chart or graphic.
- High contrast, scalable text, reduced-motion support, and no color-only meaning.
- Plain-language summaries paired with detailed evidence.
- Downloadable structured data matching visualized information.

## Staged roadmap and status

### Stage 0 — Repository safety scaffold

- [x] Create core documentation, MIT license, and ignore rules.
- [x] Define privacy, provenance, accessibility, and manual-review boundaries.
- [x] Keep archives and generated material outside version control.

### Stage 1 — Package and policy foundation

- [x] Add standard Python package metadata and a `src/` layout.
- [x] Define typed records, CLI help, path validation, and fail-closed errors.
- [x] Add tests using synthetic archives only.
- [x] Keep runtime dependencies and network processing out of the package.

### Stage 2 — Read-only ingestion

- [x] Implement standard-conversation, project, memory, user, and nested design-chat parsing.
- [x] Fingerprint inputs and verify that originals remain unchanged.
- [x] Separate source and output paths.
- [x] Exclude hidden reasoning, token budgets, safety flags, tool inputs, and tool outputs from evidence text.

### Stage 3 — Analysis and redaction

- [x] Add deterministic analysis passes with clear confidence levels.
- [x] Detect and redact known provider credentials and structural secret forms.
- [x] Produce structured findings with message-level provenance links.
- [x] Add regression tests for secret/PII/markup handling, candidate eligibility, causal tool windows, and identifier pseudonymization.

### Stage 4 — Reports and visualizations

- [x] Generate accessible Markdown and structured data.
- [x] Add a self-contained Canvas for time, themes, tools, loops, and candidate drafts.
- [x] Use keyboard-operable controls, semantic tables, non-color labels, host contrast, and static reduced-motion charts.

### Stage 5 — Candidate drafting

- [x] Generate candidate files in an isolated output directory.
- [x] Label every candidate as untrusted and uninstalled.
- [x] Require deliberate human review and a separate installation step.

### Stage 6 — Hardening and release readiness

- [x] Add threat-model, privacy, and reproducibility checks.
- [x] Test secret canaries and adversarial synthetic archives.
- [x] Reject source/output symlinks and create private files/directories securely from inception.
- [x] Persist source paths, source hashes, JSON pointers, parser versions, and redaction status with evidence.
- [x] Confirm setup, usage, and test documentation matches the package.
- [ ] Add fuzz/property testing for malformed and encoded secret forms.
- [ ] Add explicit retention, secure deletion, and credential-rotation guidance.
- [ ] Audit candidate precision manually before promoting any draft.

### Optional Stage 7 — Semantic extension

- [ ] Add a versioned local-only embedding interface after the deterministic baseline is reviewed.
- [ ] Measure cluster stability and candidate precision against a human-labeled sample.
- [ ] Keep semantic output separate from deterministic evidence and preserve extension provenance.

## Setup and testing

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
boneyard-knowledge claude-export-forced analysis-output
python -m unittest discover -s tests -v
```

The package targets Python 3.12 and newer. The current baseline was verified with Python 3.14.6.

## Definition of done

The first usable release criteria are met: version 0.2.0 processes the full export offline, revalidates source JSON hashes, category-screens drafts before persistence, traces evidence through source paths/hashes and JSON pointers, uses deterministic pseudonyms for joins, produces accessible aggregate outputs, isolates candidates, and passes 16 synthetic tests.

No candidate is approved by this milestone. Promotion requires a separate manual evidence review.
