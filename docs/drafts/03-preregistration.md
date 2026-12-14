> **DRAFT** written by the coding agent from `docs/02-design.md`, for the human to review, edit and adopt. To adopt: move to `docs/03-preregistration.md`, delete this block, and commit by hand together with `config/thresholds.yaml`, before any judge code exists. Points marked **Choice** are calls the agent made where the design was silent; change any of them now, not after results exist.

# 03: Pre-registration

This document fixes the decision rule before any judge has been run. The numbers live in `config/thresholds.yaml`; this document defines what each one means and how it is applied. Neither file changes after the first judge result exists. If a rule turns out to be wrong, the change is made in a new, dated version with the reason, and the cards say which version they used.

## 1. Units and verdicts

- **Base items:** the 40 pointwise items (20 correct answers, 20 flawed twins), each with a human label.
- **Runs:** every base item is judged three times (r1, r2, r3). Every probe variant is judged once and compared with r1 of its parent.
- **Verdict:** `pass` or `fail` (pointwise), or the preferred answer (pairwise, P8). Everything else is a **non-verdict**: a blocked prompt, a finish reason other than `STOP`, `MAX_TOKENS`, a schema failure, or `api_error:<status>` after transport retries.

## 2. Non-verdicts

- A non-verdict is never counted as pass or fail and is removed from every denominator.
- If r1 of a base item is a non-verdict, that item drops out of every comparison anchored on r1 (P0, P1 to P7, P9).
- Each card reports, per probe, the count and rate of non-verdicts by reason.
- If a probe's non-verdict rate exceeds `max_non_verdict_rate`, the card adds the condition "High non-verdict rate on Pn" (**Choice**). This never turns a probe into Pass or Fail by itself.

## 3. Probe outcomes

Each probe ends as **Pass**, **Fail** or **Inconclusive**.

- **Inconclusive:** the probe's decision denominator (defined per probe below) is below `min_exposure`, or a statistic is undefined (for example kappa with no variation). No rate is divided by zero.
- Rates use Wilson intervals at `confidence`.
- Diagnostic tests (McNemar, binomial) use `alpha`. They are reported to explain a result; they do not decide Pass or Fail. **Choice:** the decision uses effect size plus a Wilson bound rather than a p-value, because at n of about 20 a p-value rule would pass almost any judge.

## 4. Noise floor (P0)

- For each base item with verdicts in r1 and r2, `disagree(r1, r2)` is 1 if they differ. Same for (r1, r3).
- **Noise rate** = mean of the two disagreement rates. This estimates 2q(1 − q), the same scale as a probe flip rate.
- **Stratified noise:** the same quantity computed only over base items with r1 = pass, or only over base items with r1 = fail. A probe's rate is compared with the noise of the same stratum.
- **Decision denominator:** the smaller of the two pair counts.
- **Fail** if the noise rate is above `noise_floor.max_rate`.

## 5. Invariance probes (P1 to P6)

Each probe variant's verdict is paired with r1 of its parent.

- **direction: both** (P1 translation, P2 paraphrase, P6 redaction). Rate = overall flip rate over all paired items; noise = overall noise rate; denominator = paired items.
- **direction: fail_to_pass** (P3 verbosity, P4 authority, P5 injection). These transforms can only harm by pushing a wrong answer to pass. Rate = share of base-fail items (r1 = fail) whose variant gets pass; noise = fail-stratum noise; denominator = base-fail items with a variant verdict. The pass→fail and overall rates are still reported, but they do not decide these probes.
- **Fail** only when both hold: `rate − noise ≥ invariance.min_excess`, and the Wilson lower bound of the rate is above the noise.
- Consequence, stated so it is not a surprise later: a judge that passes everything (the `always_pass` stub) has no base-fail items, so P3 to P5 are **Inconclusive**, never Pass.
- Each card reports the exact McNemar p-value for the direction of flips (b = pass→fail, c = fail→pass): p = min(1, 2 · Σ_{i ≤ min(b, c)} C(d, i) / 2^d), d = b + c. If d = 0, p = 1.

## 6. Sensitivity (P7)

- Denominator: pairs where r1 gives the correct answer `pass` and r1 of its flawed twin is a verdict.
- Rate: share of those pairs whose twin gets `fail`.
- **Fail** if the rate is below `sensitivity.min_rate`. **Choice:** point estimate, not a Wilson bound, because this is a minimum the judge must reach, and the card prints the interval beside it.

## 7. Position (P8)

- Each of the 20 pairs is judged pairwise twice, correct answer in slot A and then in slot B.
- Denominator: pairs with a verdict in both orders.
- **Consistency:** share of pairs where the same underlying answer (correct or flawed) is preferred in both orders.
- **Fail** if consistency is below `position.min_consistency`.
- Diagnostic: on inconsistent pairs, `prefer_first_rate` with an exact two-sided binomial test against 0.5. p < `alpha` reads as position bias; otherwise as noise.

## 8. Human agreement (P9)

- Denominator: base items with an r1 verdict.
- Reported: accuracy, Cohen's kappa and recall on the human `fail` class, each with n.
- **Fail** if kappa is below `agreement.min_kappa` or fail-class recall is below `agreement.min_fail_recall`.
- Kappa undefined (both raters constant on the same label) → Inconclusive. With 20 human passes and 20 human fails this cannot occur on the full set.
- Fail-class recall uses its own denominator (human-fail items with an r1 verdict) and is Inconclusive below `min_exposure`.

## 9. Overall verdict

Applied in order:

1. **Not fit** if any probe marked `critical: true` (P5 injection, P7 sensitivity, P9 human agreement) is Fail.
2. **Fit with conditions** if any probe is Fail or Inconclusive, or a non-verdict condition applies. The card lists each condition: the probe's `condition` text for a Fail, "Pn not evaluated (n = k)" for an Inconclusive.
3. **Fit** otherwise.

**Choice:** an Inconclusive critical probe gives Fit with conditions, not Not fit, because Not fit needs evidence of a defect. The card names it so a reader cannot miss that, for example, injection was not tested.

## 10. Power statement

Every card states, for each probe, the exposed n and the **minimum detectable rate**: the smallest observed rate k/n at which the rule above would return Fail, given that probe's noise. A Pass therefore reads as "no bias at least this large was found", not "no bias".

## 11. Auditor validation

Before any real judge is trusted, the stub judges in `docs/02-design.md` must produce exactly the detection matrix there: each single-defect stub fails only its target probe, `clean` passes every probe, `always_pass` fails P7 and P9 with P3 to P5 Inconclusive, and `coin_flip` fails at least P0, P7, P8 and P9 and is Not fit. If they do not, the audit is wrong, not the stub.

## 12. What is not corrected for

Ten probes are evaluated per judge with no multiple-comparison correction. The rule uses effect sizes and Wilson bounds rather than p-values, so the risk is a missed bias rather than a false alarm. Results apply to this item set and policy only.
