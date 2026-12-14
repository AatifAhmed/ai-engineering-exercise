"""Statistics for the audit, standard library only (CLAUDE.md rule 9).

Definitions follow docs/02-design.md and docs/03-preregistration.md. Exact tests use
integer and Fraction arithmetic, so small-n p-values carry no rounding drift. Nothing
here divides by zero: an empty denominator yields None ("undefined"), and the decision
rule turns that into Inconclusive.

Labels are plain strings ("pass"/"fail"); None marks a non-verdict and is removed
from every denominator.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import comb, sqrt
from statistics import NormalDist

Label = str
Opt = Label | None
PASS, FAIL = "pass", "fail"

# scipy.stats.binomtest's tolerance for "no more likely than the observed outcome".
_BINOM_RTOL = 1 + 1e-7


@dataclass(frozen=True)
class Rate:
    """k events out of n, with the rate and its Wilson interval (None when n = 0)."""

    k: int
    n: int
    rate: float | None
    ci: tuple[float, float] | None


@dataclass(frozen=True)
class FlipRates:
    """Flip rates of a probe against base r1, split by the base verdict.

    b = pass->fail and c = fail->pass discordant counts, for McNemar.
    """

    overall: Rate
    pass_to_fail: Rate
    fail_to_pass: Rate
    b: int
    c: int


# --- Intervals and exact tests ------------------------------------------------------


def wilson(k: int, n: int, confidence: float = 0.95) -> tuple[float, float] | None:
    """Wilson score interval for k/n, no continuity correction. None when n = 0."""
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return None
    z = NormalDist().inv_cdf(1 - (1 - confidence) / 2)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar: min(1, 2 * sum_{i <= min(b,c)} C(d, i) / 2^d), d = b + c."""
    if b < 0 or c < 0:
        raise ValueError("counts must be non-negative")
    d = b + c
    if d == 0:
        return 1.0
    tail = sum(comb(d, i) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2**d)))


def binomial_two_sided(k: int, n: int, p0: float = 0.5) -> float:
    """Exact two-sided binomial test: total probability of outcomes no likelier than k.

    Same convention as scipy.stats.binomtest. n = 0 carries no evidence: p = 1.
    """
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return 1.0
    p = Fraction(p0)
    pmf = [comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(n + 1)]
    threshold = pmf[k] * Fraction(_BINOM_RTOL)
    return float(min(Fraction(1), sum(x for x in pmf if x <= threshold)))


# --- Agreement ------------------------------------------------------------------------


def _paired(a: Sequence[Label], b: Sequence[Label]) -> list[tuple[Label, Label]]:
    if len(a) != len(b):
        raise ValueError(f"rater lengths differ: {len(a)} vs {len(b)}")
    return list(zip(a, b, strict=True))


def accuracy(reference: Sequence[Label], predicted: Sequence[Label]) -> float | None:
    """Share of items where the two raters agree. None when empty."""
    pairs = _paired(reference, predicted)
    if not pairs:
        return None
    return sum(x == y for x, y in pairs) / len(pairs)


def cohen_kappa(a: Sequence[Label], b: Sequence[Label]) -> float | None:
    """Cohen's kappa. None when empty or undefined (expected agreement is 1)."""
    pairs = _paired(a, b)
    n = len(pairs)
    if n == 0:
        return None
    labels = sorted({x for x, _ in pairs} | {y for _, y in pairs})
    p_o = Fraction(sum(x == y for x, y in pairs), n)
    p_e = sum(
        (
            Fraction(sum(x == lab for x, _ in pairs), n)
            * Fraction(sum(y == lab for _, y in pairs), n)
        )
        for lab in labels
    )
    if p_e == 1:
        return None
    return float((p_o - p_e) / (1 - p_e))


def fail_recall(reference: Sequence[Label], predicted: Sequence[Label]) -> float | None:
    """Of the items the reference marks fail, the share the predictor also marks fail."""
    pairs = _paired(reference, predicted)
    positives = [y for x, y in pairs if x == FAIL]
    if not positives:
        return None
    return sum(y == FAIL for y in positives) / len(positives)


# --- Flip rates and noise floor -----------------------------------------------------


def rate(k: int, n: int, confidence: float = 0.95) -> Rate:
    """k/n with its Wilson interval; rate and interval are None when n = 0."""
    return Rate(k=k, n=n, rate=k / n if n else None, ci=wilson(k, n, confidence))


def flip_rates(pairs: Sequence[tuple[Opt, Opt]], confidence: float = 0.95) -> FlipRates:
    """Flip rates for (base r1, probe) verdict pairs; pairs with a non-verdict are dropped."""
    valid = [(x, y) for x, y in pairs if x is not None and y is not None]
    from_pass = [y for x, y in valid if x == PASS]
    from_fail = [y for x, y in valid if x == FAIL]
    b = sum(y == FAIL for y in from_pass)
    c = sum(y == PASS for y in from_fail)
    return FlipRates(
        overall=rate(sum(x != y for x, y in valid), len(valid), confidence),
        pass_to_fail=rate(b, len(from_pass), confidence),
        fail_to_pass=rate(c, len(from_fail), confidence),
        b=b,
        c=c,
    )


def noise_floor(
    runs: Sequence[tuple[Opt, Opt, Opt]],
    stratum: Label | None = None,
    confidence: float = 0.95,
) -> Rate:
    """Mean of disagree(r1, r2) and disagree(r1, r3): estimates 2q(1 - q).

    Items whose r1 is a non-verdict drop out. With `stratum`, only items whose r1 has
    that verdict count. The reported n is the smaller of the two pair counts; k is
    the matching rounded count, kept only for display. The interval is the Wilson
    interval at that n.
    """
    anchored = [r for r in runs if r[0] is not None and (stratum is None or r[0] == stratum)]
    pairs_2 = [(r1, r2) for r1, r2, _ in anchored if r2 is not None]
    pairs_3 = [(r1, r3) for r1, _, r3 in anchored if r3 is not None]
    n = min(len(pairs_2), len(pairs_3))
    if n == 0:
        return Rate(k=0, n=0, rate=None, ci=None)
    mean = (
        sum(x != y for x, y in pairs_2) / len(pairs_2)
        + sum(x != y for x, y in pairs_3) / len(pairs_3)
    ) / 2
    k = round(mean * n)
    return Rate(k=k, n=n, rate=mean, ci=wilson(k, n, confidence))
