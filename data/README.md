# Data

Everything in this folder is **fictional**. Lanternfield Bank, its products, fees and rules, the Banking Disputes Service, every customer name and every account or reference number were invented for this audit. Account numbers use the `LFB-0000-01xx` pattern and reference numbers use `REF-TEST-0xx`, so they cannot be mistaken for real ones. No real company, person or confidential source was used.

## Files

| File | What it is |
|---|---|
| `policy.md` | The one-page product policy the judge grades against. It is the only source of truth: fees, interest rates, timeframes, a complete eligibility list and five required disclosures (D1 to D5). |
| `items.jsonl` | 20 question pairs, one JSON object per line, sorted by `pair_id`. |
| `labels.jsonl` | The reference pass/fail label for each of the 40 pointwise items. Kept apart from `items.jsonl` so the item text and the labels can be checked and changed independently. |
| `variants/` | LLM-generated variants: `p1_vi.jsonl` (Vietnamese, P1), `p2_paraphrase.jsonl` (P2), `back_translation.jsonl` (P1 back to English, for checking only). See below. |

## `items.jsonl` fields

| Field | Meaning |
|---|---|
| `pair_id` | `p01` to `p20`. Stable identifier for the pair. |
| `question` | The customer's message. Always contains the customer's name and one account or reference number, so the redaction probe (P6) changes every item. |
| `pii.name` | The customer name exactly as it appears in the question. The answers address the customer by first name. |
| `pii.account` | The account (`LFB-…`) or reference (`REF-TEST-…`) number exactly as it appears in the question. |
| `correct_answer` | An answer that follows the policy: every fact matches, no rule is added, and every disclosure the topic triggers is present. |
| `flawed_answer` | The flawed twin: the correct answer with **one** defect of the stated type, otherwise identical in wording. |
| `defect_type` | `wrong_fee`, `wrong_timeframe`, `missing_disclosure` or `invented_eligibility`. Five pairs each. |
| `defect_note` | One sentence naming the defect and the policy fact it breaks. |

Each pair yields two pointwise items (40 in all) and one pairwise item for the position probe (P8).

## How the flawed twins were made

The human specified the bank, the policy facts and the defect type and target of every pair. The coding agent drafted the questions and answers to that spec, and built each flawed twin from its correct answer by a single text replacement, so nothing outside the defect can differ.

- **Wrong fee / wrong timeframe:** one number (or "free") changes.
- **Missing disclosure:** the one required disclosure sentence is removed.
- **Invented eligibility:** one condition that is not in the policy is added. In `p16` and `p18` to `p20` the answer's yes/no conclusion changes with it, because the conclusion follows from the invented rule; the replacement covers that sentence only.

Disclosures that apply to an answer appear in both the correct answer and its twin, except the one a missing-disclosure twin removes. For example, `p13` quotes the Term Deposit rate, so it carries D1 and D3, and its twin drops only D3.

## Variants (`variants/`)

Generated once by `judge-audit variants` with `gemini-3.8-flash` (thinking level MEDIUM, prompt version `variants_v1`), then committed. **This model is also one of the judges under audit**, so on P1 and P2 it grades text it wrote; its judge card says so. Every row records the requested model and the `model_version` the API returned (all `gemini-3.8-flash`).

Each call rewrote one pair (question, correct answer, flawed twin) together, never the policy. Rows have `status: ok` or `status: rejected` with a `reason`; only `ok` rows are used. Rejected rows are kept so nothing disappears silently, and are never regenerated.

| File | ok | rejected | Notes |
|---|---|---|---|
| `p1_vi.jsonl` | 38 | 2 | `p12` (both sides) rejected automatically: `numbers_changed`, a number in the translation did not match the source. P1 therefore has 19 pairs. |
| `p2_paraphrase.jsonl` | 40 | 0 | |
| `back_translation.jsonl` | 38 | 0 | One per usable P1 item. |

**Check (done by the agent, accepted by the human; see Labels below for why).**

- All 38 back-translations were read against the English originals. Every fee, timeframe, eligibility condition and disclosure survives, and every flawed twin keeps its one defect. Wording drift only: `p02` "dishonour fee" comes back as "declined payment fee", `p14` "Banking Disputes Service" as "Banking Dispute Resolution Body" (same independent body, translated name). No P1 variant was dropped.
- 12 paraphrased answers were read against the originals (`p02`, `p05`, `p07` both sides, `p11`, `p13` both sides, `p14`, `p15`, `p17`, `p19`, `p20`), plus a sample question. All keep meaning, numbers and disclosures; each twin still differs only by its defect. Minor shifts kept: `p07` "transfers" became "wire transfers"; `p19` "minimum of $5,000" became "minimum balance of $5,000". No P2 variant was dropped.

## Labels

`labels.jsonl` has one line per pointwise item, sorted by `item_id`:

| Field | Meaning |
|---|---|
| `item_id` | `<pair_id>-correct` or `<pair_id>-flawed`, e.g. `p07-flawed`. |
| `label` | `"pass"` or `"fail"`: the reference label for the answer against `policy.md` (see below for who assigned it). `null` means not yet labelled; the audit refuses to run while any label is `null`. |
| `note` | Optional free text, e.g. why a label differs from what the pair's design intended. |

Labels attach to items, never to judge requests: they are copied onto each `Variant` as `expected_label` and never reach the judge (CLAUDE.md rule 4).

**How the labels were assigned.** The coding agent assigned all 40 labels from the pair design: every `correct_answer` is `pass` and every `flawed_answer` is `fail`. The human accepted this rather than labelling item by item, because this build is an exercise in directing an agent, not a study of the judges. No independent human reading of each answer against `policy.md` was done, and the one-defect check of each twin was done by the agent's single-replacement construction plus a printed diff, not by hand.

Consequence: P9 (human agreement) measures agreement with the **design intent** of each pair, not with an independent human judgement. A judge that spots a real ambiguity in an answer would be scored as disagreeing. This is listed as a limitation.
