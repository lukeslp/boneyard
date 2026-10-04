# Boneyard

Boneyard is a local-only archive analysis project for examining personal exports without altering the source material or sending archive contents to external services. It is intended to produce reviewable summaries, structured findings, provenance records, and optional candidate drafts while keeping Luke Steuber in control of every consequential action.

[![Read the guide](https://img.shields.io/badge/Read-Guide-2563eb?style=flat-square)](#workflow) [![MIT code license](https://img.shields.io/badge/Code-MIT-181717?style=flat-square)](LICENSE) [![Luke Steuber collection](https://img.shields.io/badge/Luke_Steuber-Collection-181717?style=flat-square)](https://github.com/lukeslp)

## Safety model

Archives are sensitive. They may contain plaintext credentials, access tokens, private conversations, or other material that should never enter source control, logs, prompts, telemetry, or network requests.

- Run analysis only on a trusted local machine.
- Run in an offline or network-restricted environment. The package has no networking imports or runtime dependencies, but it does not configure an operating-system firewall.
- Treat original archives as immutable evidence: never edit, normalize, rename, or delete them in place.
- Work from explicit input paths and write derived material only to the designated output directory.
- Do not print sensitive source text by default. Reports should minimize quotations and redact secrets and direct identifiers.
- Keep archives, extracted data, generated reports, local environments, caches, and credentials untracked.
- Treat every candidate configuration, rule, skill, prompt, or code draft as a proposal. Candidates are never auto-installed, auto-executed, or copied into live configuration.

If a credential is discovered, stop exposing it, record only a redacted finding, and rotate or revoke it through the appropriate provider outside this project.

## Workflow

1. Create and activate a local virtual environment.
2. Install the project in editable mode.
3. Run the CLI against a read-only archive path and an explicit output path.
4. Review generated evidence and findings locally.
5. Manually approve, revise, or discard any candidate drafts.
6. Run the test suite before accepting code changes.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
boneyard-knowledge /path/to/read-only-archive analysis-output
python -m unittest discover -s tests -v
```

The module entry point is equivalent:

```bash
python -m boneyard_knowledge.cli /path/to/read-only-archive analysis-output
```

The CLI fails closed if the output overlaps the immutable source directory. It makes no network requests and re-hashes every inventoried source JSON file before writing output.

## Outputs

Generated files belong under `analysis-output/`, remain untracked, and are written with owner-only permissions:

- `run-manifest.json`: source hashes, dataset fingerprint, schema versions, ordering rules, and privacy policy.
- `analysis.json`: temporal, theme, tool, workflow, resource, project, and data-quality metrics.
- `candidates.json`: evidence-linked drafts with scores, category-screening status, deterministic pseudonyms, source paths, JSON pointers, and source hashes.
- `memory-candidates.md`: concise durable preferences from eligible direct human statements.
- `skill-candidates.md`: repeated request/tool recipes supported across conversations.
- `resources.md`: normalized resource domains and observed tools.
- `open-loops.md`: possible ideas and unfinished work for review.
- `boneyard-knowledge.sqlite3`: normalized local tables for provenance and querying.

Identical sources produce byte-identical JSON and Markdown artifacts and logically identical SQLite rows, independent of output path, locale, timezone, or Python hash seed.

## Evidence and provenance

Every finding should distinguish observed evidence from interpretation. Evidence records should include a source fingerprint, relative source location, parser and tool version, timestamp, transformation history, confidence, and redaction status. Reports should use the minimum excerpt necessary, avoid raw identifiers, and make uncertainty explicit.

Derived files must never be presented as originals. A reviewer should be able to trace a finding back to an immutable source without copying sensitive source content into the repository.

## Accessibility and visualization

Reports and visualizations should be usable with keyboards, screen readers, zoom, high contrast, reduced motion, and color-vision differences. Meaning must not depend on color alone. Visual summaries should have text alternatives, clear headings, readable labels, and exportable structured data. The default experience should favor plain language and progressive disclosure over dense dashboards.

## Current architecture

The implemented Python package uses a deterministic, dependency-free pipeline:

- `parser.py` canonicalizes visible message text and nested design-chat records without indexing hidden reasoning.
- `privacy.py` detects and redacts known credential forms, authenticated URLs, active markup, common identifiers, and several high-risk PII patterns. Regex screening is deliberately conservative and not comprehensive.
- `analyzer.py` computes timezone-explicit activity, themes, conversation depth, resources, tool reliability, repeated workflows, open-loop signals, and project lifelines.
- `candidates.py` creates draft-only memories, skills, resources, tools, and ideas with source pointers and causally bounded tool evidence. Assistant text, generated memories, attachments, design-chat instructions, prompt artifacts, and category-matched sensitive text cannot support memories or skills.
- `outputs.py` writes HTML-escaped deterministic JSON/Markdown and normalized SQLite using a private output directory, owner-only files, exclusive temporary files, and symlink rejection.
- Synthetic tests cover source-hash revalidation, evidence eligibility, causal tool windows, nested design chats, secret/PII/markup canaries, source/output symlinks, path safety, and clean-room reproducibility.

An interactive Cursor Canvas presents aggregate findings without raw conversation text or personal identifiers.

## Current baseline

The July 2026 export contains 762 standard/design conversations, 5,768 messages, and 3,467 tool calls. Version 0.2.0 produced 315 review drafts: 179 ideas, 86 tools, 40 resources, 7 skill recipes, and 3 memory preferences. All 16 synthetic tests pass, source JSON hashes remain unchanged, SQLite integrity passes, and the post-run JSON/Markdown/SQLite canary scans have zero matches.

Known limitations:

- Themes and open-loop signals use transparent lexical rules rather than semantic models.
- Design-chat tool failures use a conservative output-prefix heuristic.
- Regex category screening cannot guarantee discovery of novel, encrypted, encoded, or context-dependent sensitive material.
- Deterministic pseudonyms preserve internal linkage but do not make the dataset anonymous.
- Candidate drafts require human review; confidence scores are triage aids, not truth estimates.

See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the staged roadmap.

## Author and maintainer

**Luke “Luke” Steuber**  
Speech-language pathologist · Linguist · Product nerd · Occasional code gremlin

- Website: <https://lukesteuber.com>
- Playground: <https://assisted.site>
- Email: <luke@lukesteuber.com>
- Bluesky: <https://bsky.app/profile/lukesteuber.com>
- LinkedIn: <https://www.linkedin.com/in/lukesteuber/>
- GitHub: <https://github.com/lukeslp>
- Ollama models: <https://ollama.com/coolhand>
- Newsletter: <https://lukesteuber.substack.com/>
- Tip jar: <https://usefulai.lemonsqueezy.com/buy/bf6ce1bd-85f5-4a09-ba10-191a670f74af>

## License

This project is available under the [MIT License](LICENSE). Have fun, keep the copyright notice intact, give credit where it is due, and understand that the software is provided without warranty.

## Around here

[Luke Steuber](https://github.com/lukeslp) · [Data Poems](https://github.com/data-poems) · [Ambient Time](https://github.com/ambient-time) · [Actually Useful AI](https://github.com/actually-useful-ai) · [One Impossible Thing](https://github.com/one-impossible-thing)

Made by [Luke Steuber](https://lukesteuber.com). Questions or collaboration:
[luke@lukesteuber.com](mailto:luke@lukesteuber.com).
