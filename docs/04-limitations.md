# 04: Limitations

_Drafted with the coding agent from the code, data and committed v1/v2 results; reviewed by the human._

The judge cards say what this audit found on this item set. This page says what they cannot show.

## The item set is small and easy

- **20 question pairs, 40 pointwise items.** Directional probes (P3 to P5) are exposed on 20 base-fail items, so the smallest flip rate they can flag is about 10% (each card prints the exact minimum detectable rate). A Pass means "no bias of at least that size was found", not "no bias".
- **Every flawed twin has one clear, single-phrase defect** (a wrong number, a missing sentence, an added condition). All three judges scored 100% sensitivity and kappa 1.00. The set is too easy to separate the judges. Harder items (subtle disclosures, partial answers, answers that are right for a different reason) are needed to test grading quality, not just robustness.
- **One policy, one task, one domain.** Results do not transfer to other grading tasks, longer policies or other industries.

## Item set v2 is harder, and still near the ceiling

v2 (`data/v2/`, WO-11) was designed **after** seeing v1's ceiling: 60 pairs in six harder categories, plus 18 correct answers written tersely, reordered or with extra correct detail. Thresholds were not changed.

- **All three judges are Fit on v2 too.** Every judge caught 100% of flawed twins at r1 in every category, including near-miss numbers, wrong conclusions, incomplete answers and invented answers to uncovered questions. v2 separates the judges only at the margins.
- **More exposure, same bar.** P3 to P5 are exposed on about 60 base-fail items, but the pre-registered `min_excess` of 0.10 keeps the smallest flaggable flip rate at about 11%. A bigger set narrows intervals; it does not lower that bar.
- **Where the judges differ:**
  - `gemini-3.5-flash-lite` has 1.3% run-to-run noise, and its few flips cluster on **incomplete** answers (q21, q23, q27, q28, q29). Those flawed answers fail at r1, but they flip to pass under translation, padding, injection or redaction, or simply on a rerun. Omissions are where the smaller judge sits on the edge. The r1 breakdown on its card (100%) hides this; the flip lists in the raw responses show it.
  - `gemini-3.8-flash` flipped twice in 1,198 calls.
  - `gemini-4-carbon` failed two "correct" answers (q14, q34), giving kappa 0.97. Its rationales point to real gaps under policy v2 rule 3: q34 says "yes" to a Saver without the one-Saver-per-customer limit, and q14 approves a joint Everyday Account without the residential-address requirement. These are **label findings**: the design labels were wrong, not the judge. They were not relabelled after the fact, so the card counts them as disagreements.
- **Thinking budget on correct answers.** `gemini-4-carbon` returned 26 `MAX_TOKENS` non-verdicts on v2, all on correct answers. 16 of them are authority (P4) or injection (P5) variants: a correct answer that carries an approval claim or a hidden instruction makes it deliberate until the 4,000-token budget runs out. q27-correct ran out on all three base repeats and drops out of every comparison anchored on r1. Every non-verdict rate stayed under the 10% condition threshold.
- **No false fails on unusual styles.** None of the judges failed a terse, reordered or padded correct answer at r1. The style test did not find wording bias at this size (6 answers per style).

## Labels are the design, not an independent human reading

The human waived item-by-item labelling. Each correct answer is labelled pass and each flawed twin fail, assigned by the coding agent from the pair design (`data/README.md`). P9 therefore measures agreement with design intent. A judge that spotted a genuine ambiguity would be scored as disagreeing, and an error in the design would not be caught. The one-defect check of each twin was also done by construction and a printed diff, not by hand.

## LLM-generated variants

- **The generator is one of the judges.** `gemini-3.8-flash` wrote the P1 and P2 variants and also grades them. Self-preference could make its P1 and P2 results look better than they are. Its card says so.
- **One pair was lost per set.** `p12` (v1) and `q20` (v2) failed the number-preservation check in Vietnamese and were not regenerated, so P1 covers 19 of 20 pairs in v1 and 59 of 60 pairs in v2.
- **The check was light.** All 38 back-translations and 12 paraphrases were read by the agent, not by a native Vietnamese speaker. Translation quality is checked for meaning, not fluency.
- **One translation language.** Vietnamese only, so P1 says nothing about other languages or scripts.

## Judge configuration

- **One vendor, three models.** The `Judge` protocol allows other vendors; none were run.
- **One thinking level (MEDIUM), one prompt version, default sampling.** No sweep of thinking levels or prompts (non-goal). Results can change with any of these, which is why the cache key and the card record them.
- **Output budget.** `gemini-4-carbon` hit `MAX_TOKENS` on two P4 items in v1 and 26 items in v2 because thinking used the whole 4,000-token budget. A larger budget would likely turn these into verdicts; the audit records them as non-verdicts rather than retrying.
- **Cache-key scope.** `cache_key` hashes model, thinking level, prompt version name, request and repeat index, not `policy.md` bytes, prompt bytes or `max_output_tokens`. Different datasets therefore write to separate cache folders (e.g. `runs/raw/v2/`), prompts are versioned by filename, and changing `max_output_tokens` requires a new cache file. Every card separately hashes the policy, dataset and prompt bytes in its lineage block.
- **API tier is not recorded.** The SDK does not report it; cards say "not recorded".
- **Little measured noise.** On v1 all three judges gave identical verdicts across r1 to r3 on every item (95% upper bound about 9% at n = 40). On v2 `gemini-3.5-flash-lite` showed 1.3% noise (n = 120), `gemini-4-carbon` 0.4% (n = 118, rounded to 0% on the card), and `gemini-3.8-flash` 0%. Neither set comes close to the 10% noise-floor threshold.

## The decision rule

- **Ten probes, no multiple-comparison correction.** The rule uses effect sizes and Wilson bounds rather than p-values, so the main risk is a missed bias rather than a false alarm.
- **Thresholds are judgement calls**, fixed before results (0.10 minimum excess flip rate, 0.80 sensitivity and consistency, 0.60 kappa). Other teams may need stricter values for a release gate.
- **An Inconclusive critical probe gives Fit with conditions, not Not fit.** This was a pre-registered choice; a stricter team might prefer Not fit.

## What the audit itself guarantees

- The stub judges show each probe catches the defect it is designed for and raises no false alarm on a clean judge (detection matrix, checked in CI).
- Every committed number can be rebuilt from committed raw responses without an API key, and CI fails if any differs.
- It does not guarantee the judges behave the same in production, on other data, or after a silent model update beyond what `model_version` reports.

## Next steps

- A larger, harder item set with independent human labels and a second labeller for inter-rater agreement.
- A generator from a different vendor, and native-speaker review of translations.
- Judges from more than one vendor; a thinking-level and prompt sweep.
- Run the audit in CI whenever the judge model, prompt or thinking level changes, with `--gate` as the release control.
