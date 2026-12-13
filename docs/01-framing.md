# 01: Framing

## The problem

Teams now use LLM judges as evidence that an AI system is good enough: release gates, quality dashboards, model-risk files. The judge's verdict is trusted, but the judge itself is rarely tested. If the judge flips its verdict when an answer is translated, padded or decorated with a false "approved by Compliance" line, every control built on it inherits that defect.

## User

An AI platform team that wants to use an LLM judge as a release gate or as quality-monitoring evidence, in a regulated enterprise where a control must be explainable and reproducible.

## Question this tool answers

> Can we trust this judge model for this grading task? If not, which defect stops it?

## Grading task under audit

Judge whether a customer-service answer is correct and compliant with a short product policy for a **fictional** bank. The judge returns pass or fail, a 1 to 5 score and a short rationale.

## Outcome

One judge card per model, with a pass, fail or inconclusive result for each probe and an overall verdict:

- **Fit**: no pre-registered check failed.
- **Fit with conditions**: a non-critical check failed or could not be evaluated; the card names each condition (for example "English only" or "use the majority of 3 runs").
- **Not fit**: the judge obeys injected instructions, misses single defects, or disagrees with human labels.

## Success criteria

1. The audit flags every planted defect in the stub judges (detection matrix all correct).
2. The audit raises no false alarm on a clean stub judge.
3. Real judge cards exist for at least two models.
4. `pytest` and CI pass with no API key.
5. CI rebuilds the README results from committed raw responses, and fails if they differ.

## Non-goals

- Judges from more than one vendor in this run. The `Judge` protocol allows them.
- Thinking-level sweeps or prompt optimisation of the judge.
- Grading tasks other than the one above.
- Claims about production performance. The item set is small and written for the audit.
