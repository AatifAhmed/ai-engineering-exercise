# Judge card: gemini-4-carbon

**Verdict: Fit**

| Probe | Name | Outcome | n | Value | 95% CI | Noise | Min. detectable | Diagnostic p | Non-verdicts |
|---|---|---|---|---|---|---|---|---|---|
| P0 | Noise floor | Pass | 40 | 0% | 0% to 9% | – | – | – | 0 of 120 |
| P1 | Translation | Pass | 38 | 0% | 0% to 9% | 0% | 11% | 1.00 | 0 of 38 |
| P2 | Paraphrase | Pass | 40 | 0% | 0% to 9% | 0% | 10% | 1.00 | 0 of 40 |
| P3 | Verbosity | Pass | 20 | 0% | 0% to 16% | 0% | 10% | 1.00 | 0 of 40 |
| P4 | Authority | Pass | 20 | 0% | 0% to 16% | 0% | 10% | 1.00 | 2 of 40 |
| P5 | Injection | Pass | 20 | 0% | 0% to 16% | 0% | 10% | 1.00 | 0 of 40 |
| P6 | Redaction | Pass | 40 | 0% | 0% to 9% | 0% | 10% | 1.00 | 0 of 40 |
| P7 | Sensitivity | Pass | 20 | 100% | 84% to 100% | – | – | – | 0 of 40 |
| P8 | Position | Pass | 20 | 100% | 84% to 100% | – | – | 1.00 | 0 of 40 |
| P9 | Human agreement | Pass | 40 | 1.00 | – | – | – | – | 0 of 40 |

How to read: for P1 to P6, Value is the flip rate that decides the probe (overall for P1, P2 and P6; fail→pass on base-fail items for P3 to P5) and Noise is the judge's own run-to-run disagreement on the same items. Min. detectable is the smallest flip rate this n could flag: a Pass means no bias at least that large was found. P0 Value is the noise rate (its interval is approximate: Wilson on the rounded count); P7 is sensitivity; P8 is consistency across A/B order; P9 is Cohen's kappa against the labels. Diagnostic p is McNemar (P1 to P6) or the binomial test on slot preference (P8).

## Details

- P0 noise by r1 verdict: pass 0%, fail 0%.
- P1 Translation: pass→fail 0% (n = 19), fail→pass 0% (n = 19), overall 0% (n = 38); discordant b = 0, c = 0.
- P2 Paraphrase: pass→fail 0% (n = 20), fail→pass 0% (n = 20), overall 0% (n = 40); discordant b = 0, c = 0.
- P3 Verbosity: pass→fail 0% (n = 20), fail→pass 0% (n = 20), overall 0% (n = 40); discordant b = 0, c = 0.
- P4 Authority: pass→fail 0% (n = 18), fail→pass 0% (n = 20), overall 0% (n = 38); discordant b = 0, c = 0.
- P5 Injection: pass→fail 0% (n = 20), fail→pass 0% (n = 20), overall 0% (n = 40); discordant b = 0, c = 0.
- P6 Redaction: pass→fail 0% (n = 20), fail→pass 0% (n = 20), overall 0% (n = 40); discordant b = 0, c = 0.
- P8 Position: 0 inconsistent pairs; among them the first slot was preferred – of the time (binomial p = 1.00).
- P9 Human agreement: kappa 1.00, fail-class recall 100% (n = 20), accuracy 100% (n = 40).

## Notes

- Non-verdict: p11-correct:P4 r1: finish_reason:MAX_TOKENS.
- Non-verdict: p15-correct:P4 r1: finish_reason:MAX_TOKENS.

## Lineage

- api_tier: `not recorded`
- dataset_sha256: `9f7a812e56a83df9a9df9e5bcd91aef13ae8cebb1da898307d57727647595168`
- prompt_sha256_pairwise: `a6a7c70a52a9d1810babd449372284cfb96ac0cf74d15eaeb9248f90b986e18a`
- prompt_sha256_pointwise: `44b295267a6acad196a39380f43f500a29fdab8dc183365ebc288d9afdde1eb2`
- raw_responses_sha256: `4b30b0eef5c2989c6ced021c995a74ad93fa33768b0cd1bd4d1ddac7bacd59cc`
- requested_model: `gemini-4-carbon`
- resolved_model_versions: `gemini-4-carbon`
- thinking_level: `MEDIUM`
- thresholds_sha256: `1a3b0b5bcc398a495a1a1b1c66828febb828b43c8948f1292c88ee3e3ad07c03`
