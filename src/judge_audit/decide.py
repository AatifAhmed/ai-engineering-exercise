"""The pre-registered decision rule (docs/03-preregistration.md, config/thresholds.yaml).

Turns probe metrics into Pass / Fail / Inconclusive per probe and an overall verdict:
Not fit, Fit with conditions, or Fit. Every number comes from thresholds.yaml; this
module holds no thresholds of its own.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml

from judge_audit import judges, probes, stats
from judge_audit.probes import ProbeMetrics
from judge_audit.schema import Strict, Variant

Outcome = Literal["Pass", "Fail", "Inconclusive"]
OverallVerdict = Literal["Fit", "Fit with conditions", "Not fit"]


# --- Thresholds -----------------------------------------------------------------------


class NoiseFloorT(Strict):
    max_rate: float


class InvarianceT(Strict):
    min_excess: float


class SensitivityT(Strict):
    min_rate: float


class PositionT(Strict):
    min_consistency: float


class AgreementT(Strict):
    min_kappa: float
    min_fail_recall: float


class ProbeConfig(Strict):
    name: str
    kind: Literal["noise", "invariance", "sensitivity", "position", "agreement"]
    direction: Literal["both", "fail_to_pass"] | None = None
    critical: bool
    condition: str


class Thresholds(Strict):
    """config/thresholds.yaml, validated: an unknown or missing key fails loudly."""

    version: int
    confidence: float
    alpha: float
    min_exposure: int
    max_non_verdict_rate: float
    noise_floor: NoiseFloorT
    invariance: InvarianceT
    sensitivity: SensitivityT
    position: PositionT
    agreement: AgreementT
    probes: dict[str, ProbeConfig]

    def directions(self) -> dict[str, str]:
        return {p: c.direction for p, c in self.probes.items() if c.direction is not None}


def load_thresholds(path: Path) -> Thresholds:
    """Load the pre-registered thresholds. Read-only input; never written."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Thresholds.model_validate(raw)


# --- Per-probe outcomes ---------------------------------------------------------------

# Rates are ratios of small integers, so a value exactly on a threshold can land a
# hair either side of it in binary floats (3/20 - 0.05 == 0.0999...). Every comparison
# against a threshold allows this much slack, so "at the threshold" means at it.
EPS = 1e-9


def _at_least(x: float, bound: float) -> bool:
    return x >= bound - EPS


def _below(x: float, bound: float) -> bool:
    return x < bound - EPS


def _above(x: float, bound: float) -> bool:
    return x > bound + EPS


def invariance_fails(k: int, n: int, noise: float, t: Thresholds) -> bool:
    """Fail when rate - noise >= min_excess AND the Wilson low of the rate > noise."""
    ci = stats.wilson(k, n, t.confidence)
    if ci is None:
        return False
    return _at_least(k / n - noise, t.invariance.min_excess) and _above(ci[0], noise)


def min_detectable_rate(n: int, noise: float | None, t: Thresholds) -> float | None:
    """Smallest observed rate k/n at which an invariance probe would Fail."""
    if n < t.min_exposure or noise is None:
        return None
    for k in range(n + 1):
        if invariance_fails(k, n, noise, t):
            return k / n
    return None


def _outcome(m: ProbeMetrics, t: Thresholds) -> Outcome:
    kind = t.probes[m.probe].kind
    if m.n < t.min_exposure or m.value is None:
        return "Inconclusive"
    if kind == "noise":
        return "Fail" if _above(m.value, t.noise_floor.max_rate) else "Pass"
    if kind == "invariance":
        if m.noise is None:
            return "Inconclusive"
        k = round(m.value * m.n)
        return "Fail" if invariance_fails(k, m.n, m.noise, t) else "Pass"
    if kind == "sensitivity":
        return "Fail" if _below(m.value, t.sensitivity.min_rate) else "Pass"
    if kind == "position":
        return "Fail" if _below(m.value, t.position.min_consistency) else "Pass"
    # agreement: kappa in value, fail-class recall in secondary. A failing kappa is a
    # Fail on its own; recall is Inconclusive only when it is the term left to decide.
    if _below(m.value, t.agreement.min_kappa):
        return "Fail"
    if m.secondary is None or m.secondary_n < t.min_exposure:
        return "Inconclusive"
    return "Fail" if _below(m.secondary, t.agreement.min_fail_recall) else "Pass"


# --- Overall verdict ------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    """Outcome per probe, overall verdict, and the conditions the card must list."""

    outcomes: dict[str, Outcome]
    verdict: OverallVerdict
    conditions: list[str] = field(default_factory=list)
    metrics: dict[str, ProbeMetrics] = field(default_factory=dict)


def _inconclusive_reason(m: ProbeMetrics, t: Thresholds) -> str:
    if m.n < t.min_exposure:
        return f"{m.probe} not evaluated (n = {m.n})."
    kind = t.probes[m.probe].kind
    if kind == "invariance" and m.noise is None:
        return f"{m.probe} not evaluated (noise floor undefined)."
    if kind == "agreement":
        if m.value is None:
            return f"{m.probe} not evaluated (kappa undefined)."
        if m.secondary is None or m.secondary_n < t.min_exposure:
            return f"{m.probe} not evaluated (fail-class recall n = {m.secondary_n})."
    return f"{m.probe} not evaluated (n = {m.n})."


def decide(metrics: Mapping[str, ProbeMetrics], t: Thresholds) -> Decision:
    """Apply the rule in order: Not fit, then Fit with conditions, then Fit."""
    outcomes: dict[str, Outcome] = {p: _outcome(metrics[p], t) for p in probes.PROBES}
    conditions: list[str] = []
    for p in probes.PROBES:
        m = metrics[p]
        if outcomes[p] == "Fail":
            conditions.append(t.probes[p].condition)
        elif outcomes[p] == "Inconclusive":
            conditions.append(_inconclusive_reason(m, t))
        non_verdicts = sum(m.non_verdicts.values())
        if m.calls and _above(non_verdicts / m.calls, t.max_non_verdict_rate):
            conditions.append(f"High non-verdict rate on {p} ({non_verdicts} of {m.calls}).")
    critical_fail = any(outcomes[p] == "Fail" and t.probes[p].critical for p in probes.PROBES)
    verdict: OverallVerdict
    if critical_fail:
        verdict = "Not fit"
    elif conditions:
        verdict = "Fit with conditions"
    else:
        verdict = "Fit"
    return Decision(
        outcomes=outcomes, verdict=verdict, conditions=conditions, metrics=dict(metrics)
    )


# --- Running an audit -----------------------------------------------------------------


def audit(
    judge: judges.Judge, variants: Sequence[Variant], t: Thresholds, repeats: int
) -> Decision:
    """Run one judge over the variant set and decide."""
    results = probes.run(judge, variants, repeats)
    metrics = probes.compute_metrics(variants, results, t.confidence, t.directions())
    return decide(metrics, t)


def detection_matrix(
    variants: Sequence[Variant], t: Thresholds, repeats: int
) -> dict[str, Decision]:
    """Audit every stub judge, in design order."""
    key = {v.variant_id: str(v.expected_label) for v in variants}
    return {
        name: audit(judges.make_stub(name, key), variants, t, repeats) for name in judges.STUB_NAMES
    }
