"""Command-line entry point for judge-audit.

Subcommands are wired now so CI and docs can rely on the interface; each is
filled in by a later work order and exits 2 until then.
"""

import argparse
import sys
from collections.abc import Sequence

SUBCOMMANDS: dict[str, str] = {
    "variants": "Generate LLM-written variants (translation, paraphrase) once.",
    "run": "Run a judge over every variant and record raw responses.",
    "report": "Build judge cards and README tables from raw responses.",
    "validate": "Run stub judges and print the detection matrix.",
}

NOT_IMPLEMENTED_EXIT = 2


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level parser with one subparser per subcommand."""
    parser = argparse.ArgumentParser(
        prog="judge-audit",
        description="Test an LLM judge with metamorphic probes before relying on it.",
    )
    sub = parser.add_subparsers(dest="command", metavar="{" + ",".join(SUBCOMMANDS) + "}")
    sub.required = True
    for name, help_text in SUBCOMMANDS.items():
        sub.add_parser(name, help=help_text, description=help_text)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and dispatch; unimplemented subcommands exit 2."""
    args = build_parser().parse_args(argv)
    print(f"judge-audit {args.command}: not implemented", file=sys.stderr)
    return NOT_IMPLEMENTED_EXIT


if __name__ == "__main__":
    sys.exit(main())
