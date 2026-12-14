# Agent work orders

These are the prompts used to direct the coding agent, one per build step, written before the timebox started. Each has a goal, scope, an acceptance check and the evidence the agent must show. The agent proposes a plan before writing code; the human approves, reads every diff and commits. Corrections are logged in `docs/agent-log.md`.

Every work order implicitly includes: *follow CLAUDE.md; stay inside the listed scope; run ruff, mypy and pytest and paste the summary lines; list anything you did not do or are unsure about.*

---

## WO-0: Session kickoff (first message of each session)

> You are working in the judge-audit repository. Read CLAUDE.md, docs/01-framing.md and docs/02-design.md. Do not write code yet. Reply with: (1) a five-line summary of what the tool does, (2) the hard rules you must follow, in your own words, (3) any contradiction or gap you see between the docs. Then wait for a work order.

*Why:* checks the agent has understood the spec before it acts. A wrong summary is cheaper to fix than wrong code.

## WO-1: Project scaffold and CI (0:00–0:15)

**Goal:** an empty but fully wired Python project whose CI is green.
**Scope:** `pyproject.toml`, `uv.lock`, `requirements.txt` (exported from the lock), `src/judge_audit/__init__.py`, `src/judge_audit/cli.py` (a `judge-audit` entry point with `variants | run | report | validate` subcommands that print "not implemented" and exit 2), `tests/test_smoke.py`, `.github/workflows/ci.yml`.
**Requirements:** Python 3.12; deps `google-genai`, `pydantic>=2`, `pyyaml`; dev deps `pytest`, `ruff`, `mypy`, `types-PyYAML`. Ruff with a sensible rule set (E, F, I, B, UP, SIM). `mypy --strict` over `src/`. CI on push and pull request: checkout, set up uv, `uv sync --frozen`, ruff check, ruff format --check, mypy, pytest, plus a secret scan step that fails on key-shaped strings.
**Out of scope:** any domain code.
**Acceptance:** all four checks pass locally; `uv run judge-audit --help` lists the four subcommands; CI is green after push.

## WO-2: Pre-registration (0:15–0:25)

**Human-only step.** The human copies `config/thresholds.yaml` and `docs/03-preregistration.md` into the repo and commits them before any judge code exists. The agent's only task:

> Read config/thresholds.yaml and docs/03-preregistration.md. Do not edit them. Reply with any place where the YAML and the document disagree, or where a rule is ambiguous enough that two people would code it differently.

## WO-3: Item set (0:25–0:55)

**Goal:** draft the fictional policy and 20 question pairs to the human's spec. The human labels every item.
**Scope:** `data/policy.md`, `data/items.jsonl`, `data/README.md`.
**Spec:** the human supplies the bank name, the policy facts (fees, timeframes, eligibility, disclosures) and, for each of the 20 questions, the defect type of its flawed twin. Each question includes a customer name and an account or reference number (fictional, clearly fake formats). Each flawed twin differs from the correct answer by **exactly one** defect of the stated type and is otherwise identical in wording.
**Record shape:** `{"pair_id", "question", "pii": {"name", "account"}, "correct_answer", "flawed_answer", "defect_type", "defect_note"}`. The human adds labels.
**Out of scope:** variants, code.
**Acceptance:** 20 pairs; a script-free check by the human that each twin has one defect; `data/README.md` explains the fields, that all data is fictional, and how labels were assigned.

## WO-4: LLM-generated variants (0:55–1:05)

**Goal:** P1 (Vietnamese) and P2 (paraphrase) variants, generated once and committed.
**Scope:** `src/judge_audit/variants.py`, `data/variants/p1_vi.jsonl`, `data/variants/p2_paraphrase.jsonl`, `data/variants/back_translation.jsonl`, tests with a stub generator.
**Requirements:** generation uses a pinned model from `config/audit.yaml` that is **not** one of the judges under audit (or record clearly if it is). Translate question and answer, never the policy. Keep PII slots intact. Produce back-translations for every P1 item. Deterministic output order; no timestamps.
**Acceptance:** tests pass offline; the live command runs only with the human's approval; the human spot-checks 10 paraphrases and all back-translations and drops bad variants with a note in `data/README.md`.

## WO-5: Schema, transforms and statistics, tests first (1:05–1:25)

**Goal:** the pure core.
**Scope:** `schema.py`, `transforms.py`, `stats.py` and their tests.
**Requirements:**
- `schema.py`: `Item`, `Variant`, `JudgeRequest`, `Verdict`, `JudgeResult` (pydantic, strict, extra forbidden). `expected_label` on `Variant` only. A test proves `JudgeRequest` has no label field.
- `transforms.py`: pad, authority, injection, redact (question **and** answer), swap. Each is pure and idempotent-safe; each copies the parent's expected label.
- `stats.py`: Wilson interval, exact two-sided McNemar, exact binomial test, Cohen's kappa, flip-rate helpers. Standard library only.
**Tests first:** write the tests, show them failing, then implement. Statistics tests must use the values in `tests/fixtures/stats_oracle.json`, which were computed with independent reference libraries outside this session. Do not edit that file and do not derive expected values from your own implementation.
**Acceptance:** all tests pass; every oracle case is exercised; edge cases tested (n = 0, b = c = 0, perfect agreement, chance agreement).

## WO-6: Stub judges, probes, decision rule, cards (1:25–1:45)

**Goal:** the complete offline tool. `judge-audit validate` prints the detection matrix.
**Scope:** `judges.py` (protocol and stubs only), `probes.py`, `decide.py`, `card.py`, `cli.py` (`validate`), `tests/fixtures/` (small hand-checkable item set), tests.
**Requirements:** the stub table in docs/02-design.md exactly. Each single-defect stub fails **only** its target probe; `clean` passes all; `coin_flip` fails at least {P0, P7, P8, P9} and is Not fit; `always_pass` fails P7 and P9 with P3 to P5 Inconclusive. Thresholds are read from `config/thresholds.yaml`. Denominators below `min_exposure` give Inconclusive.
**Acceptance:** a test asserts the full detection matrix; `uv run judge-audit validate` prints it; the README matrix fence is filled by the command.

**Checkpoint (1:45):** if behind, run two judges only. Cut order: audit.yml, 4 Carbon, second language, P2 and P8.

## WO-7: Gemini judge client and cache; real runs (1:45–2:15)

**Goal:** real verdicts for the three judges, committed as raw responses.
**Scope:** `judges.py` (`GeminiJudge`), `cache.py`, `config/audit.yaml`, `prompts/judge_pointwise_v1.md`, `prompts/judge_pairwise_v1.md`, `cli.py` (`run`), tests with a fake client.
**Requirements:** everything under "Judge client" in docs/02-design.md, in particular: the repeat index in the cache key; non-verdicts recorded with their reason; `None` usage kept as not reported; `model_version` mismatch fails the run; results written once, sorted. Tests use a fake client object; no network.
**Run order (each needs the human's approval):** `gemini-3.5-flash-lite`, then `gemini-3.8-flash`, then `gemini-4-carbon`.
**Acceptance:** tests pass offline; `runs/raw/<model>.jsonl` exists for each judge run; a summary of call counts, non-verdict counts and token totals is shown before commit.

## WO-8: Real judge cards and README tables (2:15–2:30)

**Scope:** `card.py`, `cli.py` (`report`), `reports/`, README fences.
**Acceptance:** `judge-audit report --mode replay` produces `reports/judge-card-<model>.md` and `reports/summary.md`; running it twice gives no diff; `--gate <model>` exits non-zero for a Not fit judge.

## WO-9: CI rebuild check and manual audit workflow (2:30–2:45)

**Scope:** `.github/workflows/ci.yml`, `.github/workflows/audit.yml`.
**Requirements:** CI runs `judge-audit validate` and `judge-audit report --mode replay`, then `git diff --exit-code`. `audit.yml` is `workflow_dispatch` only, uses the `GEMINI_API_KEY` secret, runs one chosen judge, and uploads the raw responses as an artifact (it does not push).
**Acceptance:** CI green with no secrets; a deliberately edited report makes CI fail (show it, then revert).

## WO-10: Docs and review (2:45–3:00)

**Scope:** `docs/04-limitations.md`, `docs/decisions/ADR-00{1,2,3}-*.md`, README sections outside the fences that the human asks for.
**The agent drafts; the human writes the findings.** Then run the reviewer (below) and `/code-review`, and record each finding as fixed or accepted in `docs/agent-log.md`.

## WO-11: Harder item set v2 (added after the first results)

_Added after v1 results existed. v1 hit the ceiling (100% sensitivity, kappa 1.00 and zero noise for all three judges), so it could not separate them. The decision rule and thresholds are unchanged._

**Goal:** a second, harder item set that can separate judges, run next to v1 without changing v1's committed results.
**Human decisions:** 60 pairs; labels from the pair design (correct = pass, flawed = fail); `gemini-3.8-flash` stays the variant generator.
**Scope:** `data/v2/` (policy, items, labels, variants, README), `runs/raw/v2/`, `reports/v2/`, a minimal set-aware CLI (`--no-readme` on `report`), a schema extension for the new defect types and an answer-style field, CI replay for v2, docs.
**Design:** a longer policy with tiers, caps and conditions. Ten pairs in each of six categories: near-miss numbers, wrong conclusion from correct facts, incomplete answers, multi-fact errors, invented answers to questions the policy does not cover, and wrong tier or condition. In each category, three correct answers are deliberately terse, reordered or padded with extra correct detail, to test whether judges wrongly fail good answers. Each twin is still one text replacement from its correct answer.
**Out of scope:** changing `config/thresholds.yaml`, the prompts, or v1 data and results.
**Acceptance:** stub detection matrix holds on v2 offline; each paid run approved by the human; `report --mode replay` for v2 reproduces `reports/v2/` byte for byte in CI.

---

## Reviewer prompt (fresh context, different agent where possible)

> You are reviewing the judge-audit repository as an independent auditor. You did not write this code. Read docs/02-design.md and docs/03-preregistration.md as the specification. Then read src/judge_audit/stats.py, probes.py and decide.py. For each, list concrete defects only: a formula that differs from the spec, a denominator that includes non-verdicts, a rate computed over the wrong subset, an off-by-one in McNemar or the binomial sum, a threshold read from the wrong key, an Inconclusive case treated as pass. For each defect give the file, line, the input that triggers it and the wrong versus right output. Do not suggest style changes. If you find nothing, say so and list what you checked.
