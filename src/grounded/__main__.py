"""Command-line entry point for grounded.

Task 0.1 ships only the parser skeleton and `--help` / `--version` output.
Subcommands (ingest, embed, index, ask, baseline, eval) land in Task 0.2.
"""

from __future__ import annotations

import argparse
import sys

from grounded import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grounded",
        description=(
            "RAG from scratch over a personal Gmail corpus. "
            "Implements chunking, BM25, embeddings, hybrid retrieval, and "
            "evaluation from primitives — no retrieval frameworks."
        ),
        epilog="Subcommands land in Task 0.2. See TASKS.md for the full plan.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    del args
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
