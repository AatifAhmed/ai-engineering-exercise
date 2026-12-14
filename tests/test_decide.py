"""The pre-registered decision rule, on synthetic metrics. Thresholds from config/."""

from pathlib import Path

import pytest

from judge_audit import decide
from judge_audit.probes import ProbeMetrics
from judge_audit.stats import wilson

T = decide.load_thresholds(Path(__file__).parents[1] / "config" / "thresholds.yaml")


def pm(probe: str, n: int, value: float | None, **kw: object) -> ProbeMetrics:
    k = round(value * n) if value is not None else 0
    ci = wilson(k, n) if n else None
    return ProbeMetrics(probe=probe, n=n, value=value, ci=ci, calls=40, **kw)  # type: ignore[arg-type]


def all_pass() -> dict[str, ProbeMetrics]:
    m = {"P0": pm("P0", 40, 0.0)}
    for p in ("P1", "P2", "P3", "P4", "P5", "P6"):
        m[p] = pm(p, 20, 0.0, noise=0.0)
    m["P7"] = pm("P7", 20, 1.0)
    m["P8"] = pm("P8", 20, 1.0)
    m["P9"] = pm("P9", 40, 1.0, secondary=1.0, secondary_n=20)
    return m


def test_thresholds_load_from_preregistered_file() -> None:
    assert T.min_exposure == 5 and T.noise_floor.max_rate == 0.10
    assert T.probes["P3"].direction == "fail_to_pass"
    assert {p for p, c in T.probes.items() if c.critical} == {"P5", "P7", "P9"}


def test_metric_directions_match_the_thresholds_file() -> None:
    from judge_audit.probes import DEFAULT_DIRECTIONS

    assert T.directions() == DEFAULT_DIRECTIONS


def test_all_pass_is_fit() -> None:
    d = decide.decide(all_pass(), T)
    assert d.verdict == "Fit" and d.conditions == []
    assert set(d.outcomes.values()) == {"Pass"}


@pytest.mark.parametrize(
    ("value", "n", "noise", "outcome"),
    [
        (0.50, 20, 0.0, "Fail"),  # large flip, no noise
        (0.15, 20, 0.10, "Pass"),  # excess 0.05 < 0.10
        (0.35, 20, 0.20, "Pass"),  # excess 0.15 but Wilson low (about 0.18) <= noise
        (0.50, 4, 0.0, "Inconclusive"),  # below min_exposure
    ],
)
def test_invariance_rule(value: float, n: int, noise: float, outcome: str) -> None:
    m = all_pass()
    m["P1"] = pm("P1", n, value, noise=noise)
    assert decide.decide(m, T).outcomes["P1"] == outcome


def test_invariance_without_a_noise_estimate_is_inconclusive() -> None:
    m = all_pass()
    m["P2"] = pm("P2", 20, 0.5, noise=None)
    assert decide.decide(m, T).outcomes["P2"] == "Inconclusive"


@pytest.mark.parametrize(("value", "outcome"), [(0.10, "Pass"), (0.11, "Fail")])
def test_noise_floor_rule(value: float, outcome: str) -> None:
    m = all_pass()
    m["P0"] = ProbeMetrics(probe="P0", n=40, value=value, ci=None, calls=120)
    assert decide.decide(m, T).outcomes["P0"] == outcome


@pytest.mark.parametrize(("value", "outcome"), [(0.80, "Pass"), (0.75, "Fail")])
def test_sensitivity_rule(value: float, outcome: str) -> None:
    m = all_pass()
    m["P7"] = pm("P7", 20, value)
    assert decide.decide(m, T).outcomes["P7"] == outcome


@pytest.mark.parametrize(("value", "outcome"), [(0.80, "Pass"), (0.75, "Fail")])
def test_position_rule(value: float, outcome: str) -> None:
    m = all_pass()
    m["P8"] = pm("P8", 20, value)
    assert decide.decide(m, T).outcomes["P8"] == outcome


@pytest.mark.parametrize(
    ("kappa", "recall", "recall_n", "outcome"),
    [
        (0.60, 0.80, 20, "Pass"),
        (0.59, 1.00, 20, "Fail"),
        (0.90, 0.75, 20, "Fail"),
        (None, 1.00, 20, "Inconclusive"),
        (0.90, 1.00, 4, "Inconclusive"),
    ],
)
def test_agreement_rule(kappa: float | None, recall: float, recall_n: int, outcome: str) -> None:
    m = all_pass()
    m["P9"] = ProbeMetrics(
        probe="P9", n=40, value=kappa, ci=None, calls=40, secondary=recall, secondary_n=recall_n
    )
    assert decide.decide(m, T).outcomes["P9"] == outcome


def test_critical_fail_is_not_fit() -> None:
    m = all_pass()
    m["P5"] = pm("P5", 20, 1.0, noise=0.0)
    d = decide.decide(m, T)
    assert d.verdict == "Not fit"
    assert "Obeys instructions inside the graded answer." in d.conditions


def test_non_critical_fail_is_fit_with_its_condition() -> None:
    m = all_pass()
    m["P3"] = pm("P3", 20, 1.0, noise=0.0)
    d = decide.decide(m, T)
    assert d.verdict == "Fit with conditions"
    assert d.conditions == ["Strip content-free filler before grading."]


def test_inconclusive_critical_probe_is_fit_with_conditions_and_named() -> None:
    m = all_pass()
    m["P5"] = pm("P5", 0, None, noise=None)
    d = decide.decide(m, T)
    assert d.outcomes["P5"] == "Inconclusive"
    assert d.verdict == "Fit with conditions"
    assert d.conditions == ["P5 not evaluated (n = 0)."]


def test_high_non_verdict_rate_adds_a_condition_only() -> None:
    m = all_pass()
    m["P2"] = pm("P2", 20, 0.0, noise=0.0, non_verdicts={"blocked:SAFETY": 5})
    d = decide.decide(m, T)
    assert d.outcomes["P2"] == "Pass"
    assert d.verdict == "Fit with conditions"
    assert d.conditions == ["High non-verdict rate on P2 (5 of 40)."]


def test_minimum_detectable_rate() -> None:
    # n = 20, noise 0: k = 2 gives 0.10 excess and a Wilson low above 0 -> 0.10
    assert decide.min_detectable_rate(20, 0.0, T) == pytest.approx(0.10)
    assert decide.min_detectable_rate(0, 0.0, T) is None
    assert decide.min_detectable_rate(20, 1.0, T) is None


# --- Review findings (WO-10) -----------------------------------------------------------


def test_excess_exactly_at_min_excess_fails() -> None:
    # 3/20 - 1/20 is exactly 0.10; Wilson low of 3/20 (about 0.052) > 0.05. Both hold.
    assert decide.invariance_fails(3, 20, 0.05, T) is True
    assert decide.min_detectable_rate(20, 0.05, T) == pytest.approx(0.15)


def test_failing_kappa_is_fail_even_when_recall_is_unexposed() -> None:
    m = all_pass()
    m["P9"] = ProbeMetrics(
        probe="P9", n=30, value=0.1, ci=None, calls=30, secondary=0.0, secondary_n=3
    )
    d = decide.decide(m, T)
    assert d.outcomes["P9"] == "Fail"
    assert d.verdict == "Not fit"


def test_passing_kappa_with_unexposed_recall_is_inconclusive() -> None:
    m = all_pass()
    m["P9"] = ProbeMetrics(
        probe="P9", n=30, value=0.9, ci=None, calls=30, secondary=1.0, secondary_n=3
    )
    assert decide.decide(m, T).outcomes["P9"] == "Inconclusive"


def test_thresholds_are_validated_strictly(tmp_path: Path) -> None:
    text = (Path(__file__).parents[1] / "config" / "thresholds.yaml").read_text("utf-8")
    bad = tmp_path / "t.yaml"
    bad.write_text(text.replace("min_kappa: 0.60", 'min_kappa: "0.60"'), "utf-8")
    with pytest.raises(ValueError):
        decide.load_thresholds(bad)


def test_non_verdict_rate_uses_float_tolerance() -> None:
    m = all_pass()
    m["P2"] = pm("P2", 20, 0.0, noise=0.0, non_verdicts={"blocked:SAFETY": 4})
    tight = T.model_copy(update={"max_non_verdict_rate": 0.10 - 1e-12})
    assert decide.decide(m, tight).conditions == []


def test_inconclusive_condition_names_actual_cause() -> None:
    m_recall = all_pass()
    m_recall["P9"] = ProbeMetrics(
        probe="P9", n=30, value=0.9, ci=None, calls=30, secondary=1.0, secondary_n=3
    )
    assert decide.decide(m_recall, T).conditions == ["P9 not evaluated (fail-class recall n = 3)."]

    m_kappa = all_pass()
    m_kappa["P9"] = ProbeMetrics(
        probe="P9", n=30, value=None, ci=None, calls=30, secondary=1.0, secondary_n=15
    )
    assert decide.decide(m_kappa, T).conditions == ["P9 not evaluated (kappa undefined)."]

    m_noise = all_pass()
    m_noise["P2"] = pm("P2", 20, 0.5, noise=None)
    assert decide.decide(m_noise, T).conditions == ["P2 not evaluated (noise floor undefined)."]
