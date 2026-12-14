# ADR-002: Measure a noise floor; leave sampling settings at their defaults

_Status: accepted. Drafted by the coding agent; edited by the human._

## Context

LLM judges are not deterministic. A probe that flips 10% of verdicts means little if the judge flips 10% of verdicts on the unchanged item. Teams also deploy judges with default sampling, so forcing `temperature=0` or a fixed `seed` would audit a configuration nobody runs, and `seed` is not a guarantee of determinism.

## Decision

- Every base item is judged three times (r1, r2, r3). The noise floor (P0) is the mean of disagree(r1, r2) and disagree(r1, r3), which estimates 2q(1 − q): the same scale as a probe's flip rate against r1. "Not all three agree" would estimate 3q(1 − q) and make every probe too easy to pass.
- Noise is also computed per r1 stratum, so a fail→pass probe (P3 to P5) is compared with fail-stratum noise.
- An invariance probe fails only if its flip rate exceeds the matching noise by the pre-registered `min_excess` and its Wilson lower bound is above the noise.
- `temperature`, `seed` and `safety_settings` are not set; thinking level is set to MEDIUM for every judge because defaults differ by model.
- The repeat index is part of the cache key, otherwise r2 and r3 would be served from r1's cache entry and noise would read a false 0%.

## Consequences

- Three calls per base item: 120 of the 398 calls per judge.
- All three judges measured 0% noise at n = 40 (95% upper bound about 9%). The noise floor did its job but did not bind on this item set.
- A judge with high noise fails P0 and gets the condition "use the majority verdict of 3 runs".
