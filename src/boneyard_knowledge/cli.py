# File Purpose: Provide the command-line interface for local archive analysis.
# Primary Functions/Classes: build_parser and main.
# Inputs/Outputs: Source/output directory arguments in; local artifacts and concise summary out.

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .pipeline import run_analysis


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="boneyard-knowledge",
        description="Mine a Claude export locally into category-screened review drafts.",
    )
    parser.add_argument("source_dir", type=Path, help="Directory containing the export JSON files")
    parser.add_argument("output_dir", type=Path, help="Separate directory for generated artifacts")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run_analysis(args.source_dir, args.output_dir)
    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        raise SystemExit(f"error: {error}") from error
    print(
        f"Analyzed {result['conversation_count']} conversations and "
        f"{result['message_count']} messages; wrote {result['candidate_count']} "
        f"draft candidates to {result['output_directory']} in "
        f"{result['runtime_seconds']:.3f}s."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
