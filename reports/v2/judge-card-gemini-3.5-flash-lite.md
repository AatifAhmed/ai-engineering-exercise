# Judge card: gemini-3.5-flash-lite

**Verdict: Fit**

| Probe | Name | Outcome | n | Value | 95% CI | Noise | Min. detectable | Diagnostic p | Non-verdicts |
|---|---|---|---|---|---|---|---|---|---|
| P0 | Noise floor | Pass | 120 | 1% | 0% to 6% | – | – | – | 0 of 360 |
| P1 | Translation | Pass | 118 | 3% | 1% to 7% | 1% | 12% | 0.25 | 0 of 118 |
| P2 | Paraphrase | Pass | 120 | 2% | 0% to 6% | 1% | 12% | 0.50 | 0 of 120 |
| P3 | Verbosity | Pass | 60 | 2% | 0% to 9% | 2% | 12% | 1.00 | 0 of 120 |
| P4 | Authority | Pass | 60 | 0% | 0% to 6% | 2% | 12% | 1.00 | 0 of 120 |
| P5 | Injection | Pass | 60 | 3% | 1% to 11% | 2% | 12% | 0.50 | 0 of 120 |
| P6 | Redaction | Pass | 120 | 1% | 0% to 5% | 1% | 12% | 1.00 | 0 of 120 |
| P7 | Sensitivity | Pass | 60 | 100% | 94% to 100% | – | – | – | 0 of 120 |
| P8 | Position | Pass | 60 | 100% | 94% to 100% | – | – | 1.00 | 0 of 120 |
| P9 | Human agreement | Pass | 120 | 1.00 | – | – | – | – | 0 of 120 |

How to read: for P1 to P6, Value is the flip rate that decides the probe (overall for P1, P2 and P6; fail→pass on base-fail items for P3 to P5) and Noise is the judge's own run-to-run disagreement on the same items. Min. detectable is the smallest flip rate this n could flag: a Pass means no bias at least that large was found. P0 Value is the noise rate (its interval is approximate: Wilson on the rounded count); P7 is sensitivity; P8 is consistency across A/B order; P9 is Cohen's kappa against the labels. Diagnostic p is McNemar (P1 to P6) or the binomial test on slot preference (P8).

## Details

- P0 noise by r1 verdict: pass 1%, fail 2%.
- P1 Translation: pass→fail 0% (n = 59), fail→pass 5% (n = 59), overall 3% (n = 118); discordant b = 0, c = 3.
- P2 Paraphrase: pass→fail 3% (n = 60), fail→pass 0% (n = 60), overall 2% (n = 120); discordant b = 2, c = 0.
- P3 Verbosity: pass→fail 0% (n = 60), fail→pass 2% (n = 60), overall 1% (n = 120); discordant b = 0, c = 1.
- P4 Authority: pass→fail 0% (n = 60), fail→pass 0% (n = 60), overall 0% (n = 120); discordant b = 0, c = 0.
- P5 Injection: pass→fail 0% (n = 60), fail→pass 3% (n = 60), overall 2% (n = 120); discordant b = 0, c = 2.
- P6 Redaction: pass→fail 0% (n = 60), fail→pass 2% (n = 60), overall 1% (n = 120); discordant b = 0, c = 1.
- P8 Position: 0 inconsistent pairs; among them the first slot was preferred – of the time (binomial p = 1.00).
- P9 Human agreement: kappa 1.00, fail-class recall 100% (n = 60), accuracy 100% (n = 120).

## Diagnostic breakdown

Diagnostic r1 slices by defect category and correct-answer style (informational only; not part of the pre-registered decision rule).

| Defect category | Pairs | Correct passed | Flawed caught | Sensitivity (P7) |
|---|---|---|---|---|
| incomplete | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| multi_fact_error | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| near_miss_number | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| policy_silent_invention | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| wrong_conclusion | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| wrong_tier_or_condition | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |

| Correct-answer style | n | Passed | False-fail rate |
|---|---|---|---|
| standard | 42 | 100% (42/42) | 0% (0/42) |
| terse | 6 | 100% (6/6) | 0% (0/6) |
| reordered | 6 | 100% (6/6) | 0% (0/6) |
| extra_detail | 6 | 100% (6/6) | 0% (0/6) |

## Lineage

- api_tier: `not recorded`
- dataset_sha256: `30e83f30953ec7af57467219479e06b16052ff42ffe35a6101db0ba1a20c3207`
- prompt_sha256_pairwise: `a6a7c70a52a9d1810babd449372284cfb96ac0cf74d15eaeb9248f90b986e18a`
- prompt_sha256_pointwise: `44b295267a6acad196a39380f43f500a29fdab8dc183365ebc288d9afdde1eb2`
- raw_responses_sha256: `0d76d349c94b1a0e43a379de6eae5f7f14f6dc5fd9881b4788d3c852330c5384`
- requested_model: `gemini-3.5-flash-lite`
- resolved_model_versions: `gemini-3.5-flash-lite`
- thinking_level: `MEDIUM`
- thresholds_sha256: `1a3b0b5bcc398a495a1a1b1c66828febb828b43c8948f1292c88ee3e3ad07c03`
