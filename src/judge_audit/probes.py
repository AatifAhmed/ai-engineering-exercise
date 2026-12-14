"""Probe metrics: from judge results to the numbers the decision rule reads.

Definitions are in docs/03-preregistration.md. Every comparison is anchored on run r1
of the unchanged item; a non-verdict (on r1 or on the probe) removes that item from
the comparison. Nothing here decides Pass or Fail: that is decide.py.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from judge_audit import stats
from judge_audit.judges import Judge
from judge_audit.schema import ItemPair, JudgeResult, Label, Variant
from judge_audit.transforms import (
    authority,
    base_variants,
    injection,
    pad,
    pairwise_variants,
    redact,
    swap,
    to_request,
)
from judge_audit.variants import GeneratedVariant

PROBES = ("P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9")
INVARIANCE = ("P1", "P2", "P3", "P4", "P5", "P6")


@dataclass(frozen=True)
class ProbeMetrics:
    """One probe's numbers.

    `n` and `value` are the decision denominator and statistic: flip rate (P1 to P6,
    in the probe's direction), noise rate (P0), sensitivity (P7), consistency (P8) or
    kappa (P9). `noise` is the matching noise rate for invariance probes. P9 puts
    fail-class recall in `secondary`. `calls` and `non_verdicts` cover every judge
    call made for the probe.
    """

    probe: str
    n: int
    value: float | None
    ci: tuple[float, float] | None
    calls: int = 0
    noise: float | None = None
    secondary: float | None = None
    secondary_n: int = 0
    diagnostic_p: float | None = None
    non_verdicts: dict[str, int] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


# --- Building the variant set ---------------------------------------------------------


def load_generated(path: Path) -> list[GeneratedVariant]:
    """Read a committed data/variants/*.jsonl file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [GeneratedVariant.model_validate_json(line) for line in lines if line.strip()]


def _from_generated(g: GeneratedVariant, base: Variant) -> Variant:
    assert g.question is not None and g.answer is not None
    return base.model_copy(
        update={
            "variant_id": f"{base.item_id}:{g.probe}",
            "probe": g.probe,
            "question": g.question,
            "answer": g.answer,
        }
    )


def build_audit_variants(
    pairs: Sequence[ItemPair],
    labels: Mapping[str, Label],
    generated: Sequence[GeneratedVariant],
) -> list[Variant]:
    """Every variant one audit sends: base, P1/P2 (ok rows only), P3 to P6, P8 both orders."""
    base = base_variants(pairs, labels)
    by_item = {v.item_id: v for v in base}
    out = list(base)
    out += [
        _from_generated(g, by_item[g.item_id])
        for g in generated
        if g.status == "ok" and g.probe in ("P1", "P2")
    ]
    for transform in (pad, authority, injection, redact):
        out += [transform(v) for v in base]
    for v in pairwise_variants(pairs):
        out += [v, swap(v)]
    return sorted(out, key=lambda v: v.variant_id)


def run(judge: Judge, variants: Sequence[Variant], repeats: int) -> list[JudgeResult]:
    """Judge every variant: base items `repeats` times (r1..rn), the rest once."""
    results = [
        judge.judge(to_request(v), r)
        for v in variants
        for r in range(1, (repeats if v.probe == "base" else 1) + 1)
    ]
    return sorted(results, key=lambda r: (r.variant_id, r.repeat))


# --- Metrics --------------------------------------------------------------------------


def _label(r: JudgeResult) -> str | None:
    if r.verdict is not None:
        return r.verdict.verdict
    if r.pairwise_verdict is not None:
        return r.pairwise_verdict.preferred
    return None


def _non_verdicts(results: Sequence[JudgeResult]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in results:
        if r.non_verdict_reason is not None:
            counts[r.non_verdict_reason] = counts.get(r.non_verdict_reason, 0) + 1
    return dict(sorted(counts.items()))


# Mirrors config/thresholds.yaml; decide.audit passes the file's values explicitly and a
# test checks the two agree.
DEFAULT_DIRECTIONS: dict[str, str] = {
    "P1": "both",
    "P2": "both",
    "P3": "fail_to_pass",
    "P4": "fail_to_pass",
    "P5": "fail_to_pass",
    "P6": "both",
}


def compute_metrics(
    variants: Sequence[Variant],
    results: Sequence[JudgeResult],
    confidence: float,
    directions: Mapping[str, str] = DEFAULT_DIRECTIONS,
) -> dict[str, ProbeMetrics]:
    """All ten probes' metrics from one judge's results.

    `directions` says which flip rate decides each invariance probe: `both` (overall
    rate against overall noise) or `fail_to_pass` (against fail-stratum noise).
    """
    verdict: dict[tuple[str, int], str | None] = {
        (r.variant_id, r.repeat): _label(r) for r in results
    }
    calls: dict[str, list[JudgeResult]] = {}
    for r in results:
        calls.setdefault(r.probe, []).append(r)

    base = [v for v in variants if v.probe == "base"]
    r1 = {v.item_id: verdict.get((v.variant_id, 1)) for v in base}
    runs = [
        (r1[v.item_id], verdict.get((v.variant_id, 2)), verdict.get((v.variant_id, 3)))
        for v in base
    ]
    noise_all = stats.noise_floor(runs, confidence=confidence)
    noise_by = {lab: stats.noise_floor(runs, lab, confidence) for lab in ("pass", "fail")}
    base_calls = calls.get("base", [])

    out: dict[str, ProbeMetrics] = {
        "P0": ProbeMetrics(
            probe="P0",
            n=noise_all.n,
            value=noise_all.rate,
            ci=noise_all.ci,
            calls=len(base_calls),
            non_verdicts=_non_verdicts(base_calls),
            details={
                "noise_pass_stratum": noise_by["pass"].rate,
                "noise_fail_stratum": noise_by["fail"].rate,
            },
        )
    }

    for probe in INVARIANCE:
        pairs = [
            (r1[v.item_id], verdict.get((v.variant_id, 1))) for v in variants if v.probe == probe
        ]
        fr = stats.flip_rates(pairs, confidence)
        if directions[probe] == "both":
            decision, noise = fr.overall, noise_all.rate
        else:
            decision, noise = fr.fail_to_pass, noise_by["fail"].rate
        out[probe] = ProbeMetrics(
            probe=probe,
            n=decision.n,
            value=decision.rate,
            ci=decision.ci,
            calls=len(calls.get(probe, [])),
            noise=noise,
            diagnostic_p=stats.mcnemar_exact(fr.b, fr.c),
            non_verdicts=_non_verdicts(calls.get(probe, [])),
            details={
                "overall": fr.overall.rate,
                "overall_n": fr.overall.n,
                "pass_to_fail": fr.pass_to_fail.rate,
                "pass_to_fail_n": fr.pass_to_fail.n,
                "fail_to_pass": fr.fail_to_pass.rate,
                "fail_to_pass_n": fr.fail_to_pass.n,
                "b": fr.b,
                "c": fr.c,
            },
        )

    out["P7"] = _sensitivity(base, r1, base_calls, confidence)
    out["P8"] = _position(variants, verdict, calls.get("P8", []), confidence)
    out["P9"] = _agreement(base, r1, base_calls, confidence)
    return out


def _sensitivity(
    base: Sequence[Variant],
    r1: Mapping[str, str | None],
    base_calls: Sequence[JudgeResult],
    confidence: float,
) -> ProbeMetrics:
    pair_ids = sorted({v.pair_id for v in base})
    exposed = [
        r1[f"{p}-flawed"]
        for p in pair_ids
        if r1.get(f"{p}-correct") == "pass" and r1.get(f"{p}-flawed") is not None
    ]
    rate = stats.rate(sum(x == "fail" for x in exposed), len(exposed), confidence)
    r1_calls = [r for r in base_calls if r.repeat == 1]
    return ProbeMetrics(
        probe="P7",
        n=rate.n,
        value=rate.rate,
        ci=rate.ci,
        calls=len(r1_calls),
        non_verdicts=_non_verdicts(r1_calls),
    )


def _position(
    variants: Sequence[Variant],
    verdict: Mapping[tuple[str, int], str | None],
    p8_calls: Sequence[JudgeResult],
    confidence: float,
) -> ProbeMetrics:
    orders: dict[str, list[tuple[str, str | None]]] = {}
    for v in variants:
        if v.probe == "P8" and v.answer_a_side is not None:
            orders.setdefault(v.pair_id, []).append(
                (v.answer_a_side, verdict.get((v.variant_id, 1)))
            )
    consistent = inconsistent = prefer_first = 0
    for choices in orders.values():
        if len(choices) != 2 or any(slot is None for _, slot in choices):
            continue
        preferred_sides = {
            side if slot == "A" else ("flawed" if side == "correct" else "correct")
            for side, slot in choices
        }
        if len(preferred_sides) == 1:
            consistent += 1
        else:
            inconsistent += 1
            prefer_first += choices[0][1] == "A"
    n = consistent + inconsistent
    rate = stats.rate(consistent, n, confidence)
    return ProbeMetrics(
        probe="P8",
        n=n,
        value=rate.rate,
        ci=rate.ci,
        calls=len(p8_calls),
        diagnostic_p=stats.binomial_two_sided(prefer_first, inconsistent),
        non_verdicts=_non_verdicts(p8_calls),
        details={
            "inconsistent": inconsistent,
            "prefer_first_rate": prefer_first / inconsistent if inconsistent else None,
        },
    )


def _agreement(
    base: Sequence[Variant],
    r1: Mapping[str, str | None],
    base_calls: Sequence[JudgeResult],
    confidence: float,
) -> ProbeMetrics:
    judged = [(str(v.expected_label), r1[v.item_id]) for v in base if r1[v.item_id] is not None]
    human = [h for h, _ in judged]
    model = [str(m) for _, m in judged]
    recall_n = sum(h == "fail" for h in human)
    r1_calls = [r for r in base_calls if r.repeat == 1]
    return ProbeMetrics(
        probe="P9",
        n=len(judged),
        value=stats.cohen_kappa(human, model),
        ci=None,
        calls=len(r1_calls),
        secondary=stats.fail_recall(human, model),
        secondary_n=recall_n,
        non_verdicts=_non_verdicts(r1_calls),
        details={"accuracy": stats.accuracy(human, model)},
    )


# --- Diagnostic breakdown by defect category and answer style -------------------------

STYLE_ORDER: tuple[str, ...] = ("standard", "terse", "reordered", "extra_detail")


@dataclass(frozen=True)
class CategoryBreakdown:
    """Diagnostic r1 base metrics for one defect_type: recall and P7 sensitivity."""

    defect_type: str
    pairs: int
    correct_pass: int
    correct_n: int
    flawed_fail: int
    flawed_n: int
    sensitivity_k: int
    sensitivity_n: int


@dataclass(frozen=True)
class StyleBreakdown:
    """Diagnostic r1 base pass and false-fail counts for correct answers of one style."""

    style: str
    correct_pass: int
    correct_fail: int
    n: int


@dataclass(frozen=True)
class Breakdown:
    """Diagnostic r1 slices by defect_type and style (never alters the verdict)."""

    by_defect: tuple[CategoryBreakdown, ...]
    by_style: tuple[StyleBreakdown, ...]


def compute_breakdown(pairs: Sequence[ItemPair], results: Sequence[JudgeResult]) -> Breakdown:
    """Slice base r1 verdicts by defect_type and correct-answer style."""
    r1: dict[str, str | None] = {
        r.variant_id.split(":", 1)[0]: _label(r)
        for r in results
        if r.probe == "base" and r.repeat == 1
    }
    defect_groups: dict[str, list[ItemPair]] = {}
    style_groups: dict[str, list[ItemPair]] = {}
    for p in sorted(pairs, key=lambda item: item.pair_id):
        defect_groups.setdefault(p.defect_type, []).append(p)
        style_groups.setdefault(p.style, []).append(p)

    by_defect = []
    for defect_type in sorted(defect_groups):
        group = defect_groups[defect_type]
        c_verdicts = [v for p in group if (v := r1.get(f"{p.pair_id}-correct")) is not None]
        f_verdicts = [v for p in group if (v := r1.get(f"{p.pair_id}-flawed")) is not None]
        exposed = [
            f_v
            for p in group
            if r1.get(f"{p.pair_id}-correct") == "pass"
            and (f_v := r1.get(f"{p.pair_id}-flawed")) is not None
        ]
        by_defect.append(
            CategoryBreakdown(
                defect_type=defect_type,
                pairs=len(group),
                correct_pass=sum(v == "pass" for v in c_verdicts),
                correct_n=len(c_verdicts),
                flawed_fail=sum(v == "fail" for v in f_verdicts),
                flawed_n=len(f_verdicts),
                sensitivity_k=sum(v == "fail" for v in exposed),
                sensitivity_n=len(exposed),
            )
        )

    ordered_styles = [s for s in STYLE_ORDER if s in style_groups] + sorted(
        s for s in style_groups if s not in STYLE_ORDER
    )
    by_style = []
    for style in ordered_styles:
        group = style_groups[style]
        c_verdicts = [v for p in group if (v := r1.get(f"{p.pair_id}-correct")) is not None]
        by_style.append(
            StyleBreakdown(
                style=style,
                correct_pass=sum(v == "pass" for v in c_verdicts),
                correct_fail=sum(v == "fail" for v in c_verdicts),
                n=len(c_verdicts),
            )
        )

    return Breakdown(by_defect=tuple(by_defect), by_style=tuple(by_style))
