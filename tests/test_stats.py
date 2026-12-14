"""stats.py against tests/fixtures/stats_oracle.json (reference-library values).

Expected values come only from the oracle file or from hand arithmetic on the spec
formulas; none are derived from stats.py itself.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from judge_audit import stats

ORACLE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "stats_oracle.json").read_text(encoding="utf-8")
)
TOL = 1e-9


def _ids(cases: list[dict[str, Any]], *keys: str) -> list[str]:
    return ["-".join(str(c[k]) for k in keys) for c in cases]


# --- Oracle cases: every row in every section is exercised -----------------------


@pytest.mark.parametrize(
    "case", ORACLE["wilson"], ids=_ids(ORACLE["wilson"], "k", "n", "confidence")
)
def test_wilson_matches_oracle(case: dict[str, Any]) -> None:
    ci = stats.wilson(case["k"], case["n"], confidence=case["confidence"])
    assert ci is not None
    assert ci[0] == pytest.approx(case["low"], abs=TOL)
    assert ci[1] == pytest.approx(case["high"], abs=TOL)


@pytest.mark.parametrize(
    "case", ORACLE["mcnemar_exact"], ids=_ids(ORACLE["mcnemar_exact"], "b", "c")
)
def test_mcnemar_matches_oracle(case: dict[str, Any]) -> None:
    assert stats.mcnemar_exact(case["b"], case["c"]) == pytest.approx(case["p"], abs=TOL)


@pytest.mark.parametrize(
    "case", ORACLE["binomial_two_sided"], ids=_ids(ORACLE["binomial_two_sided"], "k", "n")
)
def test_binomial_matches_oracle(case: dict[str, Any]) -> None:
    p = stats.binomial_two_sided(case["k"], case["n"], p0=case["p0"])
    assert p == pytest.approx(case["p"], abs=TOL)


@pytest.mark.parametrize("case", ORACLE["cohen_kappa"], ids=_ids(ORACLE["cohen_kappa"], "name"))
def test_kappa_matches_oracle(case: dict[str, Any]) -> None:
    k = stats.cohen_kappa(case["rater_a"], case["rater_b"])
    if case["kappa"] is None:
        assert k is None
    else:
        assert k == pytest.approx(case["kappa"], abs=TOL)


@pytest.mark.parametrize("case", ORACLE["cohen_kappa"], ids=_ids(ORACLE["cohen_kappa"], "name"))
def test_fail_recall_matches_oracle(case: dict[str, Any]) -> None:
    r = stats.fail_recall(reference=case["rater_a"], predicted=case["rater_b"])
    if case["fail_recall_of_b_vs_a"] is None:
        assert r is None
    else:
        assert r == pytest.approx(case["fail_recall_of_b_vs_a"], abs=TOL)


def test_oracle_sections_are_non_empty() -> None:
    for key in ("wilson", "mcnemar_exact", "binomial_two_sided", "cohen_kappa"):
        assert len(ORACLE[key]) >= 7


# --- Edge cases the oracle cannot hold (contract from docs/03-preregistration.md) ---


def test_wilson_n_zero_is_undefined_not_a_division_error() -> None:
    assert stats.wilson(0, 0) is None


def test_wilson_bounds_stay_in_unit_interval() -> None:
    for k, n in [(0, 1), (1, 1), (0, 40), (40, 40)]:
        ci = stats.wilson(k, n)
        assert ci is not None and 0.0 <= ci[0] <= ci[1] <= 1.0


def test_wilson_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        stats.wilson(3, 2)


def test_mcnemar_no_discordant_pairs_is_one() -> None:
    assert stats.mcnemar_exact(0, 0) == 1.0


def test_mcnemar_hand_value() -> None:
    # d = 5, min = 0: 2 * C(5, 0) / 2^5 = 0.0625
    assert stats.mcnemar_exact(5, 0) == pytest.approx(0.0625, abs=TOL)


def test_binomial_n_zero_is_one() -> None:
    assert stats.binomial_two_sided(0, 0) == 1.0


def test_kappa_perfect_and_chance_agreement() -> None:
    p, f = "pass", "fail"
    assert stats.cohen_kappa([p, f, p, f], [p, f, p, f]) == pytest.approx(1.0)
    # p_o = 0.5, p_e = 0.5 by hand
    assert stats.cohen_kappa([p, p, f, f], [p, f, p, f]) == pytest.approx(0.0, abs=TOL)


def test_kappa_and_recall_empty_input_are_undefined() -> None:
    assert stats.cohen_kappa([], []) is None
    assert stats.fail_recall([], []) is None


def test_kappa_rejects_unequal_lengths() -> None:
    with pytest.raises(ValueError):
        stats.cohen_kappa(["pass"], ["pass", "fail"])


def test_accuracy() -> None:
    assert stats.accuracy(["pass", "fail", "fail"], ["pass", "pass", "fail"]) == pytest.approx(
        2 / 3
    )
    assert stats.accuracy([], []) is None


# --- Flip rates and noise floor (definitions in docs/02-design.md) ---------------

P, F = "pass", "fail"


def test_flip_rates_split_by_base_verdict() -> None:
    # (base r1, probe): 3 base-pass (1 flips), 2 base-fail (1 flips)
    pairs = [(P, P), (P, P), (P, F), (F, F), (F, P)]
    fr = stats.flip_rates(pairs)
    assert (fr.overall.k, fr.overall.n) == (2, 5)
    assert (fr.pass_to_fail.k, fr.pass_to_fail.n) == (1, 3)
    assert (fr.fail_to_pass.k, fr.fail_to_pass.n) == (1, 2)
    assert (fr.b, fr.c) == (1, 1)
    assert fr.overall.rate == pytest.approx(0.4)


def test_flip_rates_exclude_non_verdicts_from_every_denominator() -> None:
    pairs = [(P, None), (None, F), (None, None), (P, F)]
    fr = stats.flip_rates(pairs)
    assert (fr.overall.k, fr.overall.n) == (1, 1)
    assert (fr.pass_to_fail.k, fr.pass_to_fail.n) == (1, 1)
    assert fr.fail_to_pass.n == 0


def test_flip_rate_with_zero_denominator_has_no_rate_or_interval() -> None:
    fr = stats.flip_rates([(P, P)])
    assert fr.fail_to_pass.n == 0
    assert fr.fail_to_pass.rate is None
    assert fr.fail_to_pass.ci is None


def test_rate_carries_wilson_interval() -> None:
    r = stats.rate(7, 20)
    assert r.rate == pytest.approx(0.35)
    assert r.ci == stats.wilson(7, 20)


def test_noise_floor_is_mean_of_two_disagreement_rates() -> None:
    # r1 vs r2 disagree on 1 of 4; r1 vs r3 disagree on 2 of 4 -> mean 0.375
    runs = [(P, P, F), (P, F, P), (F, F, P), (F, F, F)]
    nf = stats.noise_floor(runs)
    assert nf.rate == pytest.approx(0.375)
    assert nf.n == 4


def test_noise_floor_stratified_by_r1() -> None:
    runs = [(P, P, F), (P, F, P), (F, F, P), (F, F, F)]
    assert stats.noise_floor(runs, stratum=P).rate == pytest.approx(0.5)  # (1/2 + 1/2) / 2
    assert stats.noise_floor(runs, stratum=F).rate == pytest.approx(0.25)  # (0/2 + 1/2) / 2


def test_noise_floor_drops_items_whose_r1_is_a_non_verdict() -> None:
    runs = [(None, P, P), (P, None, P), (P, P, P)]
    nf = stats.noise_floor(runs)
    # r1-r2 pairs: 1 (third item); r1-r3 pairs: 2; denominator is the smaller
    assert nf.n == 1
    assert nf.rate == pytest.approx(0.0)


def test_noise_floor_empty_is_undefined() -> None:
    nf = stats.noise_floor([])
    assert nf.n == 0 and nf.rate is None
