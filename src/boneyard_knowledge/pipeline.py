# File Purpose: Orchestrate deterministic immutable analysis and private persistence.
# Primary Functions/Classes: run_analysis.
# Inputs/Outputs: Source/output directories in; reproducible artifacts and volatile CLI summary out.

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from . import __version__
from .analyzer import analyze_archive
from .candidates import generate_candidates
from .outputs import source_inventory, write_outputs
from .parser import parse_archive


def _validate_paths(source_dir: Path, output_dir: Path) -> tuple[Path, Path]:
    source_input = source_dir.expanduser().absolute()
    output_input = output_dir.expanduser().absolute()
    if source_input.is_symlink():
        raise ValueError("Source root must not be a symlink")
    if output_input.is_symlink():
        raise ValueError("Output directory must not be a symlink")
    source = source_input.resolve()
    output = output_input.resolve()
    if not source.is_dir():
        raise NotADirectoryError("Source directory does not exist")
    if output == source or source in output.parents:
        raise ValueError("Output directory must not be inside the immutable source directory")
    return source, output


def _dataset_fingerprint(inventory: list[dict[str, Any]]) -> str:
    canonical = json.dumps(
        inventory,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def run_analysis(source_dir: Path, output_dir: Path) -> dict[str, Any]:
    started = time.perf_counter()
    source, output = _validate_paths(source_dir, output_dir)
    inventory_before = source_inventory(source)
    source_hashes = {item["path"]: item["sha256"] for item in inventory_before}
    archive = parse_archive(source, source_hashes)
    analysis = analyze_archive(archive)
    generation = generate_candidates(
        archive.conversations,
        generated_memory_records=archive.generated_memory_records,
    )
    candidates = generation.candidates
    analysis["candidate_counts"] = dict(
        sorted(Counter(candidate.kind for candidate in candidates).items())
    )
    analysis["evidence_exclusions"] = generation.exclusion_counts
    inventory_after = source_inventory(source)
    if inventory_before != inventory_after:
        raise RuntimeError("Source archive changed during analysis; no output was written")
    manifest = {
        "schema_version": 3,
        "tool": "boneyard-knowledge",
        "tool_version": __version__,
        "algorithm_version": "3",
        "analysis_schema_version": "3",
        "candidate_schema_version": "2",
        "dataset_fingerprint": _dataset_fingerprint(inventory_before),
        "timezone": {
            "primary": "UTC",
            "secondary": "America/Los_Angeles",
        },
        "ordering_rules": [
            "source inventory by relative POSIX path",
            "conversations by source kind then UUID",
            "messages by timestamp then UUID",
            "candidates by kind, descending score, then stable ID",
            "JSON object keys lexicographically sorted",
        ],
        "source_inventory": inventory_before,
        "source_file_count": len(inventory_before),
        "source_bytes": sum(item["bytes"] for item in inventory_before),
        "source_json_hashes_reverified": True,
        "runtime_networking": {
            "networking_imports": [],
            "declared_runtime_dependencies": [],
        },
        "candidate_status": "draft",
        "privacy_policy": {
            "candidate_category_screening_applied": True,
            "generated_memories_used_as_evidence": False,
            "assistant_text_corroborates_human_facts": False,
            "sensitive_candidate_categories_excluded": [
                "health",
                "finance",
                "location",
                "relationship",
                "legal",
                "third-party personal facts",
            ],
        },
    }
    write_outputs(output, manifest, analysis, candidates, archive.conversations)
    return {
        "conversation_count": len(archive.conversations),
        "message_count": sum(len(item.messages) for item in archive.conversations),
        "candidate_count": len(candidates),
        "runtime_seconds": round(time.perf_counter() - started, 6),
        "output_directory": str(output),
    }
