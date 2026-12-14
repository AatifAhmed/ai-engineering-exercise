# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numpy", "scipy", "statsmodels", "scikit-learn"]
# ///
"""Compute tests/fixtures/stats_oracle.json with independent reference libraries.

Run by the human, outside the coding-agent session, in an isolated environment:

    uv run --script scripts/make_stats_oracle.py > tests/fixtures/stats_oracle.json

The agent chose the input cases below; every expected value comes from statsmodels,
scipy or scikit-learn, and each one is cross-checked against a second library (or, for
the binomial test, an exact rational sum) before it is written. The script never
imports judge_audit, so it cannot check the implementation against itself.

Edge cases the libraries cannot compute (n = 0) are not in the oracle. Their
behaviour is a contract fixed in docs/03-preregistration.md and tested directly.
"""

import json
import math
import sys
from fractions import Fraction
from importlib.metadata import version
from math import comb
from typing import Any

import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import cohen_kappa_score, recall_score
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.inter_rater import cohens_kappa
from statsmodels.stats.proportion import proportion_confint

TOL = 1e-12

WILSON_CASES = [
    (0, 1, 0.95),
    (1, 1, 0.95),
    (0, 5, 0.95),
    (1, 5, 0.95),
    (5, 5, 0.95),
    (3, 10, 0.95),
    (0, 20, 0.95),
    (7, 20, 0.95),
    (10, 20, 0.95),
    (20, 20, 0.95),
    (1, 40, 0.95),
    (20, 40, 0.95),
    (39, 40, 0.95),
    (13, 37, 0.95),
    (7, 20, 0.90),
    (7, 20, 0.99),
]

MCNEMAR_CASES = [
    (0, 0),
    (1, 0),
    (0, 1),
    (1, 1),
    (3, 0),
    (5, 0),
    (6, 1),
    (10, 2),
    (4, 4),
    (7, 3),
    (0, 20),
    (12, 13),
    (2, 9),
]

BINOMIAL_CASES = [
    (0, 1),
    (1, 1),
    (0, 5),
    (1, 5),
    (2, 5),
    (5, 5),
    (0, 10),
    (3, 10),
    (8, 10),
    (9, 12),
    (4, 17),
    (10, 20),
    (15, 20),
]

P, F = "pass", "fail"
KAPPA_CASES: list[tuple[str, list[str], list[str]]] = [
    ("perfect_agreement", [P, P, F, F, P, F], [P, P, F, F, P, F]),
    ("chance_agreement", [P, P, F, F], [P, F, P, F]),
    ("total_disagreement", [P, F, P, F], [F, P, F, P]),
    ("always_pass_vs_balanced", [P] * 20 + [F] * 20, [P] * 40),
    ("both_constant_same_label", [P] * 6, [P] * 6),
    ("imbalanced_10", [P, P, P, P, P, P, P, F, F, F], [P, P, P, P, P, F, P, F, P, F]),
    ("balanced_40_mostly_agree", [P] * 20 + [F] * 20, [P] * 18 + [F] * 2 + [F] * 17 + [P] * 3),
]


def clean(x: float) -> float | None:
    """NaN becomes null in JSON: the statistic is undefined."""
    return None if math.isnan(x) else float(x)


def close(a: float, b: float) -> bool:
    if math.isnan(a) and math.isnan(b):
        return True
    return abs(a - b) <= TOL


def check(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"cross-check failed: {what}")


def wilson_cases() -> list[dict[str, Any]]:
    out = []
    for k, n, conf in WILSON_CASES:
        low, high = proportion_confint(k, n, alpha=1 - conf, method="wilson")
        ci = binomtest(k, n).proportion_ci(confidence_level=conf, method="wilson")
        check(close(low, ci.low) and close(high, ci.high), f"wilson {k}/{n} @ {conf}")
        out.append({"k": k, "n": n, "confidence": conf, "low": float(low), "high": float(high)})
    return out


def exact_two_sided_binomial(k: int, n: int) -> float:
    """Exact rational reference at p = 0.5: sum of outcomes no more likely than k."""
    probs = [Fraction(comb(n, i), 2**n) for i in range(n + 1)]
    return float(min(Fraction(1), sum(p for p in probs if p <= probs[k])))


def mcnemar_cases() -> list[dict[str, Any]]:
    out = []
    for b, c in MCNEMAR_CASES:
        p = float(mcnemar(np.array([[10, b], [c, 10]]), exact=True).pvalue)
        d = b + c
        ref = 1.0 if d == 0 else float(binomtest(min(b, c), d, 0.5).pvalue)
        check(close(p, ref), f"mcnemar b={b} c={c}")
        out.append({"b": b, "c": c, "p": p})
    return out


def binomial_cases() -> list[dict[str, Any]]:
    out = []
    for k, n in BINOMIAL_CASES:
        p = float(binomtest(k, n, 0.5, alternative="two-sided").pvalue)
        check(close(p, exact_two_sided_binomial(k, n)), f"binomial {k}/{n}")
        out.append({"k": k, "n": n, "p0": 0.5, "p": p})
    return out


def kappa_cases() -> list[dict[str, Any]]:
    out = []
    labels = [P, F]
    for name, a, b in KAPPA_CASES:
        k_sk = float(cohen_kappa_score(a, b, labels=labels))
        table = np.array(
            [
                [sum(x == r and y == s for x, y in zip(a, b, strict=True)) for s in labels]
                for r in labels
            ]
        )
        k_sm = float(cohens_kappa(table, return_results=False))
        check(close(k_sk, k_sm), f"kappa {name}")
        recall = float(recall_score(a, b, pos_label=F, zero_division=np.nan))
        out.append(
            {
                "name": name,
                "rater_a": a,
                "rater_b": b,
                "kappa": clean(k_sk),
                "fail_recall_of_b_vs_a": clean(recall),
            }
        )
    return out


def main() -> None:
    oracle = {
        "_meta": {
            "generator": "scripts/make_stats_oracle.py",
            "note": "Values from reference libraries, cross-checked; null = undefined.",
            "libraries": {
                name: version(name) for name in ("numpy", "scipy", "statsmodels", "scikit-learn")
            },
            "tolerance_used_for_cross_checks": TOL,
        },
        "wilson": wilson_cases(),
        "mcnemar_exact": mcnemar_cases(),
        "binomial_two_sided": binomial_cases(),
        "cohen_kappa": kappa_cases(),
    }
    json.dump(oracle, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
