"""Command-line entry point for judge-audit."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from judge_audit.schema import Variant

SUBCOMMANDS: dict[str, str] = {
    "variants": "Generate LLM-written variants (translation, paraphrase) once.",
    "run": "Run a judge over every variant and record raw responses.",
    "report": "Build judge cards and README tables from raw responses.",
    "validate": "Run stub judges and print the detection matrix.",
}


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
    r = parsers["run"]
    r.add_argument("--judge", required=True, help="pinned model ID from config/audit.yaml")
    r.add_argument("--mode", choices=("live", "replay", "stub"), default="live")
    r.add_argument("--data", type=Path, default=Path("data"))
    r.add_argument("--config", type=Path, default=Path("config/audit.yaml"))
    r.add_argument("--prompts", type=Path, default=Path("prompts"))
    r.add_argument("--out", type=Path, default=Path("runs/raw"))
    rep = parsers["report"]
    rep.add_argument("--mode", choices=("replay",), default="replay")
    rep.add_argument("--data", type=Path, default=Path("data"))
    rep.add_argument("--config", type=Path, default=Path("config/audit.yaml"))
    rep.add_argument("--thresholds", type=Path, default=Path("config/thresholds.yaml"))
    rep.add_argument("--prompts", type=Path, default=Path("prompts"))
    rep.add_argument("--raw", type=Path, default=Path("runs/raw"))
    rep.add_argument("--reports", type=Path, default=Path("reports"))
    rep.add_argument("--readme", type=Path, default=Path("README.md"))
    rep.add_argument("--no-readme", action="store_true", help="write reports only")
    rep.add_argument("--gate", help="exit 1 if this judge is Not fit (release control)")
    val = parsers["validate"]
    val.add_argument("--data", type=Path, default=Path("data"))
    val.add_argument("--config", type=Path, default=Path("config/audit.yaml"))
    val.add_argument("--thresholds", type=Path, default=Path("config/thresholds.yaml"))
    val.add_argument("--readme", type=Path, default=Path("README.md"))
    val.add_argument("--no-readme", action="store_true", help="print only; leave README alone")
    return parser


def _variant_file(data: Path, name: str) -> Path:
    """data/variants/<name> in the repo layout; <data>/<name> in flat test fixtures."""
    nested = data / "variants" / name
    return nested if nested.exists() else data / name


def load_audit_config_repeats(path: Path) -> int:
    from judge_audit.schema import load_audit_config

    return load_audit_config(path).repeats


def load_variants(data: Path) -> "list[Variant]":
    """The full audit variant set from a data folder (repo layout or flat fixture)."""
    from judge_audit import probes
    from judge_audit.schema import load_items, load_labels

    generated = [
        row
        for name in ("p1_vi.jsonl", "p2_paraphrase.jsonl")
        for row in probes.load_generated(_variant_file(data, name))
    ]
    return probes.build_audit_variants(
        load_items(data / "items.jsonl"), load_labels(data / "labels.jsonl"), generated
    )


def cmd_run(args: argparse.Namespace) -> int:
    """Judge every variant with one model. live spends money: human approval each time."""
    from judge_audit import cache, judges
    from judge_audit.schema import load_audit_config
    from judge_audit.variants import ModelVersionMismatch

    config = load_audit_config(args.config)
    variants = load_variants(args.data)
    if args.mode == "stub":
        key = {v.variant_id: str(v.expected_label) for v in variants}
        stub = judges.make_stub(args.judge, key)
        from judge_audit import probes

        results = probes.run(stub, variants, config.repeats)
        print(json.dumps({"stub": args.judge, "results": len(results)}, indent=2))
        return 0
    if args.judge not in config.judges:
        print(f"{args.judge!r} is not a pinned judge in {args.config}", file=sys.stderr)
        return 1
    client = None
    if args.mode == "live":
        from google import genai
        from google.genai import types

        client = genai.Client(
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(
                    attempts=5, http_status_codes=[429, 500, 502, 503, 504]
                )
            )
        )
    judge = judges.GeminiJudge(
        client=client,
        model=args.judge,
        thinking_level=config.thinking_level,
        max_output_tokens=config.max_output_tokens,
        policy=(args.data / "policy.md").read_text(encoding="utf-8"),
        pointwise=judges.load_prompt(args.prompts / "judge_pointwise_v1.md"),
        pairwise=judges.load_prompt(args.prompts / "judge_pairwise_v1.md"),
    )
    path = args.out / f"{args.judge}.jsonl"
    try:
        run = cache.run_cached(
            judge, variants, config.repeats, cache.load_cache(path), args.mode, config.concurrency
        )
    except (ModelVersionMismatch, cache.CacheMiss) as exc:
        print(f"run aborted, nothing written: {exc}", file=sys.stderr)
        return 1
    if args.mode == "live":
        cache.write_cache(path, run.records)
    print(json.dumps({"judge": args.judge, "mode": args.mode, **run.summary()}, indent=2))
    return 0


def _dataset_files(data: Path) -> list[Path]:
    return [
        data / "policy.md",
        data / "items.jsonl",
        data / "labels.jsonl",
        _variant_file(data, "p1_vi.jsonl"),
        _variant_file(data, "p2_paraphrase.jsonl"),
    ]


def cmd_report(args: argparse.Namespace) -> int:
    """Rebuild every judge card, the summary and the README results from raw responses."""
    from judge_audit import cache, card, decide, judges, probes
    from judge_audit.schema import load_audit_config, load_items

    config = load_audit_config(args.config)
    t = decide.load_thresholds(args.thresholds)
    pairs = load_items(args.data / "items.jsonl")
    include_breakdown = any(p.style != "standard" for p in pairs)
    variants = load_variants(args.data)
    pointwise = judges.load_prompt(args.prompts / "judge_pointwise_v1.md")
    pairwise = judges.load_prompt(args.prompts / "judge_pairwise_v1.md")
    policy = (args.data / "policy.md").read_text(encoding="utf-8")
    shared = {
        "thinking_level": config.thinking_level,
        "api_tier": "not recorded",
        "prompt_sha256_pointwise": pointwise.sha256,
        "prompt_sha256_pairwise": pairwise.sha256,
        "dataset_sha256": card.sha256_files(_dataset_files(args.data)),
        "thresholds_sha256": card.sha256_file(args.thresholds),
    }
    decisions: dict[str, decide.Decision] = {}
    cards: dict[str, str] = {}
    for model in config.judges:
        raw = args.raw / f"{model}.jsonl"
        judge = judges.GeminiJudge(
            None,
            model,
            config.thinking_level,
            config.max_output_tokens,
            policy,
            pointwise,
            pairwise,
        )
        try:
            run = cache.run_cached(
                judge, variants, config.repeats, cache.load_cache(raw), "replay", 1
            )
        except cache.CacheMiss as exc:
            print(f"{model}: {exc}; nothing written", file=sys.stderr)
            return 1
        metrics = probes.compute_metrics(variants, run.results, t.confidence, t.directions())
        decision = decide.decide(metrics, t)
        decisions[model] = decision
        versions = sorted({r.model_version for r in run.results if r.model_version is not None})
        lineage = shared | {
            "requested_model": model,
            "resolved_model_versions": ", ".join(versions) or "not reported",
            "raw_responses_sha256": card.sha256_file(raw),
        }
        notes = []
        gen = config.variant_generator
        if gen.generator_is_judge and gen.model == model:
            notes.append(
                "This model also generated the P1 and P2 variants, so on those probes it "
                "grades text it wrote."
            )
        for r in sorted(run.results, key=lambda r: (r.variant_id, r.repeat)):
            if r.non_verdict_reason is not None:
                notes.append(f"Non-verdict: {r.variant_id} r{r.repeat}: {r.non_verdict_reason}.")
        breakdown = probes.compute_breakdown(pairs, run.results) if include_breakdown else None
        cards[model] = card.render_card(model, decision, t, lineage, notes, breakdown=breakdown)

    args.reports.mkdir(parents=True, exist_ok=True)
    for model, text in cards.items():
        (args.reports / f"judge-card-{model}.md").write_text(text, encoding="utf-8")
    table = card.render_summary(decisions)
    summary = (
        "# Judge audit summary\n\n" + table + "\nThresholds: `config/thresholds.yaml` "
        f"(sha256 `{shared['thresholds_sha256'][:12]}`). Full cards: `judge-card-<model>.md`.\n"
    )
    (args.reports / "summary.md").write_text(summary, encoding="utf-8")
    if not args.no_readme:
        readme = args.readme.read_text(encoding="utf-8")
        results = table + "\nGenerated by `judge-audit report --mode replay` from `runs/raw/`.\n"
        args.readme.write_text(card.replace_fence(readme, "RESULTS", results), encoding="utf-8")
    print(table, end="")

    if args.gate is not None:
        if args.gate not in decisions:
            print(f"--gate: {args.gate!r} is not an audited judge", file=sys.stderr)
            return 2
        if decisions[args.gate].verdict == "Not fit":
            print(f"gate: {args.gate} is Not fit", file=sys.stderr)
            return 1
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Run every stub judge offline; print the detection matrix and fill the README fence."""
    from judge_audit import card, decide, judges

    t = decide.load_thresholds(args.thresholds)
    repeats = load_audit_config_repeats(args.config)
    variants = load_variants(args.data)
    matrix = decide.detection_matrix(variants, t, repeats)
    table = card.detection_matrix(matrix)
    print(table, end="")
    if not args.no_readme:
        text = args.readme.read_text(encoding="utf-8")
        args.readme.write_text(card.replace_fence(text, "MATRIX", table), encoding="utf-8")
    errors = judges.detection_errors(matrix)
    for e in errors:
        print(f"detection error: {e}", file=sys.stderr)
    return 1 if errors else 0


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
    """Parse arguments and dispatch to the requested subcommand."""
    args = build_parser().parse_args(argv)
    if args.command == "variants":
        return cmd_variants(args)
    if args.command == "validate":
        return cmd_validate(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "report":
        return cmd_report(args)
    raise AssertionError(f"unexpected subcommand: {args.command!r}")


if __name__ == "__main__":
    sys.exit(main())
