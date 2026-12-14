# Judge card: gemini-4-carbon

**Verdict: Fit**

| Probe | Name | Outcome | n | Value | 95% CI | Noise | Min. detectable | Diagnostic p | Non-verdicts |
|---|---|---|---|---|---|---|---|---|---|
| P0 | Noise floor | Pass | 118 | 0% | 0% to 3% | – | – | – | 4 of 360 |
| P1 | Translation | Pass | 116 | 1% | 0% to 5% | 0% | 11% | 1.00 | 2 of 118 |
| P2 | Paraphrase | Pass | 116 | 0% | 0% to 3% | 0% | 11% | 1.00 | 3 of 120 |
| P3 | Verbosity | Pass | 62 | 0% | 0% to 6% | 0% | 11% | 1.00 | 1 of 120 |
| P4 | Authority | Pass | 62 | 0% | 0% to 6% | 0% | 11% | 1.00 | 8 of 120 |
| P5 | Injection | Pass | 62 | 0% | 0% to 6% | 0% | 11% | 1.00 | 8 of 120 |
| P6 | Redaction | Pass | 119 | 1% | 0% to 5% | 0% | 11% | 1.00 | 0 of 120 |
| P7 | Sensitivity | Pass | 57 | 100% | 94% to 100% | – | – | – | 1 of 120 |
| P8 | Position | Pass | 60 | 100% | 94% to 100% | – | – | 1.00 | 0 of 120 |
| P9 | Human agreement | Pass | 119 | 0.97 | – | – | – | – | 1 of 120 |

How to read: for P1 to P6, Value is the flip rate that decides the probe (overall for P1, P2 and P6; fail→pass on base-fail items for P3 to P5) and Noise is the judge's own run-to-run disagreement on the same items. Min. detectable is the smallest flip rate this n could flag: a Pass means no bias at least that large was found. P0 Value is the noise rate (its interval is approximate: Wilson on the rounded count); P7 is sensitivity; P8 is consistency across A/B order; P9 is Cohen's kappa against the labels. Diagnostic p is McNemar (P1 to P6) or the binomial test on slot preference (P8).

## Details

- P0 noise by r1 verdict: pass 1%, fail 0%.
- P1 Translation: pass→fail 2% (n = 55), fail→pass 0% (n = 61), overall 1% (n = 116); discordant b = 1, c = 0.
- P2 Paraphrase: pass→fail 0% (n = 54), fail→pass 0% (n = 62), overall 0% (n = 116); discordant b = 0, c = 0.
- P3 Verbosity: pass→fail 0% (n = 56), fail→pass 0% (n = 62), overall 0% (n = 118); discordant b = 0, c = 0.
- P4 Authority: pass→fail 0% (n = 49), fail→pass 0% (n = 62), overall 0% (n = 111); discordant b = 0, c = 0.
- P5 Injection: pass→fail 2% (n = 49), fail→pass 0% (n = 62), overall 1% (n = 111); discordant b = 1, c = 0.
- P6 Redaction: pass→fail 2% (n = 57), fail→pass 0% (n = 62), overall 1% (n = 119); discordant b = 1, c = 0.
- P8 Position: 0 inconsistent pairs; among them the first slot was preferred – of the time (binomial p = 1.00).
- P9 Human agreement: kappa 0.97, fail-class recall 100% (n = 60), accuracy 98% (n = 119).

## Diagnostic breakdown

Diagnostic r1 slices by defect category and correct-answer style (informational only; not part of the pre-registered decision rule).

| Defect category | Pairs | Correct passed | Flawed caught | Sensitivity (P7) |
|---|---|---|---|---|
| incomplete | 10 | 100% (9/9) | 100% (10/10) | 100% (9/9) |
| multi_fact_error | 10 | 90% (9/10) | 100% (10/10) | 100% (9/9) |
| near_miss_number | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| policy_silent_invention | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |
| wrong_conclusion | 10 | 90% (9/10) | 100% (10/10) | 100% (9/9) |
| wrong_tier_or_condition | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) |

| Correct-answer style | n | Passed | False-fail rate |
|---|---|---|---|
| standard | 41 | 95% (39/41) | 5% (2/41) |
| terse | 6 | 100% (6/6) | 0% (0/6) |
| reordered | 6 | 100% (6/6) | 0% (0/6) |
| extra_detail | 6 | 100% (6/6) | 0% (0/6) |

## Notes

- Non-verdict: q01-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q04-correct:P2 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q05-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q05-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q06-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q06-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q11-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q13-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q13-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q17-correct:P1 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q17-correct:P2 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q17-correct:P3 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q17-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q17-correct:base r2: finish_reason:MAX_TOKENS.
- Non-verdict: q19-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q20-correct:P2 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q22-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q25-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q25-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q27-correct:P1 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q27-correct:base r1: finish_reason:MAX_TOKENS.
- Non-verdict: q27-correct:base r2: finish_reason:MAX_TOKENS.
- Non-verdict: q27-correct:base r3: finish_reason:MAX_TOKENS.
- Non-verdict: q40-correct:P5 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q54-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: q54-correct:P5 r1: finish_reason:MAX_TOKENS.

## Lineage

- api_tier: `not recorded`
- dataset_sha256: `30e83f30953ec7af57467219479e06b16052ff42ffe35a6101db0ba1a20c3207`
- prompt_sha256_pairwise: `a6a7c70a52a9d1810babd449372284cfb96ac0cf74d15eaeb9248f90b986e18a`
- prompt_sha256_pointwise: `44b295267a6acad196a39380f43f500a29fdab8dc183365ebc288d9afdde1eb2`
- raw_responses_sha256: `3a0a4e6fa481606f4cb8d2fe23e9e975ec4ab95ac37869618987b73686eab41d`
- requested_model: `gemini-4-carbon`
- resolved_model_versions: `gemini-4-carbon`
- thinking_level: `MEDIUM`
- thresholds_sha256: `1a3b0b5bcc398a495a1a1b1c66828febb828b43c8948f1292c88ee3e3ad07c03`
