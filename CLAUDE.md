# CLAUDE.md: judge-audit

Instructions for any coding agent working in this repository. `AGENTS.md` is a link to this file, so every agent reads the same rules.

## What this is

judge-audit tests an LLM judge before a team relies on it. It applies metamorphic probes (changes that must not move the verdict, and one change that must), compares flip rates with the judge's own run-to-run noise, checks agreement with human labels, and writes a judge card with a Fit / Fit with conditions / Not fit verdict.

Read before working: `docs/01-framing.md` (what and why), `docs/02-design.md` (the spec), `docs/03-preregistration.md` and `config/thresholds.yaml` (the decision rule, fixed before any results).

## Commands

```bash
uv sync                                   # install pinned deps
uv run ruff check . && uv run ruff format --check .
uv run mypy                               # strict, src/ only
uv run pytest -q                          # offline, no API key
uv run judge-audit validate               # stub judges -> detection matrix
uv run judge-audit report --mode replay   # rebuild reports from runs/raw/, no network
```

Live runs need the human's approval each time (they spend money):

```bash
uv run --env-file ~/.config/judge-audit.env judge-audit run --judge <model-id>
```

## Layout

```
src/judge_audit/   schema, transforms, variants, judges, cache, stats, probes, decide, card, cli
config/            audit.yaml (judges, thinking level, repeats, concurrency); thresholds.yaml (pre-registered, read-only)
data/              policy.md, items.jsonl, variants/*.jsonl
prompts/           judge prompt templates, versioned (_v1, _v2 ...)
runs/raw/          committed raw judge responses (the cache)
reports/           generated judge cards and summary
tests/             unit tests; tests/fixtures/ holds small hand-checked inputs
docs/              framing, design, pre-registration, limitations, ADRs, agent log
```

## Hard rules

1. **No network in tests.** Tests use stub judges and `tests/fixtures/` only. No test may need an API key.
2. **Secrets.** Never read, print, copy or source `~/.config/judge-audit.env`, and never print environment variables. The only allowed use is `uv run --env-file ~/.config/judge-audit.env judge-audit run|variants ...`. A hook enforces this.
3. **Pre-registration is read-only.** Never edit `config/thresholds.yaml`, `docs/03-preregistration.md` or `tests/fixtures/stats_oracle.json`. They are fixed inputs from outside this session. If you think one is wrong, stop and say so.
4. **Labels never reach the judge.** `expected_label` lives on `Variant` only, never on `JudgeRequest`. Prompts and cache keys are built from `JudgeRequest` only.
5. **Pinned models.** Use exact model IDs from `config/audit.yaml`; no aliases, no `-latest`. Record `model_version` from every response and fail the run if it differs from the requested model.
6. **Non-verdicts are outcomes.** Blocked prompts, non-`STOP` finish reasons, `MAX_TOKENS` and schema failures are recorded with their reason, never retried into a verdict and never counted as pass or fail. Usage fields can be `None`: store "not reported", never 0.
7. **Determinism.** Generated files contain no wall-clock timestamps, are sorted by key, and are written once per run. `judge-audit report --mode replay` must reproduce committed reports byte for byte.
8. **README fences.** `report` edits the README only between `<!-- BEGIN:RESULTS -->`/`<!-- END:RESULTS -->` and `<!-- BEGIN:MATRIX -->`/`<!-- END:MATRIX -->`. Never touch prose outside them.
9. **Statistics are standard library only.** No scipy. Every function in `stats.py` is tested against the reference values in `tests/fixtures/stats_oracle.json`.
10. **Scope.** Do the one work order you were given. Do not refactor, rename or "improve" files outside its scope. If the spec is ambiguous, ask; do not guess.
11. **No confidential material.** The repo must not name any real company or person, or quote any confidential source material. Use the fictional bank in `data/policy.md` only.

## How to work (every task)

1. Restate the goal and propose a short plan (files you will touch, tests you will write). Wait for approval.
2. For pure logic (transforms, stats, probes, decide): write the failing tests first, show them failing, then implement.
3. Run `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q` and paste the summary lines.
4. Report: what changed, what you did not do, anything you are unsure about. Say "done" only when step 3 is green and the work order's acceptance check is met.
5. The human reads the diff and approves each commit and push; the agent then makes it (the `ask` rules in `.claude/settings.json` prompt for each one). Commit messages: imperative subject under 72 characters, a body that says why, and a `Co-Authored-By:` trailer for agent-written work. One logical change per commit.

## Style

Python 3.12, type hints everywhere, `mypy --strict` on `src/`, pydantic v2 models with `strict=True` and `extra="forbid"`. Small pure functions. Docstrings say what and why, not how. No print statements in library code; the CLI prints.
