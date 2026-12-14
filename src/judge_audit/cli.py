"""Command-line entry point for judge-audit.

Subcommands are wired now so CI and docs can rely on the interface; each is
filled in by its work order and exits 2 until then.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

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
    parsers = {
        name: sub.add_parser(name, help=help_text, description=help_text)
        for name, help_text in SUBCOMMANDS.items()
    }
    v = parsers["variants"]
    v.add_argument("--config", type=Path, default=Path("config/audit.yaml"))
    v.add_argument("--items", type=Path, default=Path("data/items.jsonl"))
    v.add_argument("--out", type=Path, default=Path("data/variants"))
    return parser


def cmd_variants(args: argparse.Namespace) -> int:
    """Live generation of P1, P2 and back-translations. Spends money: human approval only."""
    from google import genai
    from google.genai import types

    from judge_audit.schema import load_audit_config, load_items
    from judge_audit.variants import (
        GeminiGenerator,
        ModelVersionMismatch,
        generate_all,
        summarise,
        write_variant_set,
    )

    config = load_audit_config(args.config).variant_generator
    if config.model is None:
        print("variant_generator.model is not set in config/audit.yaml", file=sys.stderr)
        return 1
    client = genai.Client(
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(
                attempts=5, http_status_codes=[429, 500, 502, 503, 504]
            )
        )
    )
    try:
        variants = generate_all(load_items(args.items), GeminiGenerator(client, config), config)
    except ModelVersionMismatch as exc:
        print(f"model version mismatch, nothing written: {exc}", file=sys.stderr)
        return 1
    write_variant_set(variants, args.out)
    print(json.dumps(summarise(variants), indent=2, sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and dispatch; unimplemented subcommands exit 2."""
    args = build_parser().parse_args(argv)
    if args.command == "variants":
        return cmd_variants(args)
    print(f"judge-audit {args.command}: not implemented", file=sys.stderr)
    return NOT_IMPLEMENTED_EXIT


if __name__ == "__main__":
    sys.exit(main())
