# Agent log

A record of how the coding agent was directed and corrected. Only real events: each entry says what was asked, what the agent did, what the human changed and why. Work orders are in `docs/agent-workorders.md`; the controls are in `docs/05-agent-operating-model.md`.

## Summary

| Measure | Value |
|---|---|
| Work orders issued | 12 (WO-0 to WO-11, all complete) |
| Human corrections / scope decisions logged | 5 (WO-2 fixed inputs, WO-3 label waiver, WO-4 generator choice, WO-11 parallel runs, WO-11 freeze label findings) |
| Defects caught by tests / self-checks before commit | 3 (WO-4 config leak, WO-8 smoke test write, WO-9 `git revert -q`) |
| Defects caught by review (Sonnet reviewer, `/code-review`, second-agent audit) | 15 fixed (7 in WO-10, 8 in second-agent audit), 1 rejected after a test |
| Commits blocked by the quality gate | 0 |
| Commits blocked by the confidentiality hook | 0 |

## Per step

Minutes are commit-to-commit wall clock from `git log` (includes live API run time in WO-4, WO-7 and WO-11). Prompt counts were not recorded.

| WO | Step | Minutes | Prompts | Corrections | Caught by tests | Caught by review | Commit(s) |
|---|---|---|---|---|---|---|---|
| 0 | Kickoff and design gaps | 4 | – | 0 | 0 (1 hook block) | 0 | `1958d7c`, `ce990e7` |
| 1 | Scaffold and CI | 1 | – | 0 | 0 | 0 | `f9ede5c` |
| 2 | Pre-registration and oracle | 6 | – | 1 | 0 | 0 | `14a0381`, `279c946` |
| 3 | Item set (v1) | 7 | – | 1 | 0 | 0 | `a8c6ef2`, `d791cc3`, `41ab3ba` |
| 4 | Variants (v1) | 15 | – | 1 | 1 | 0 | `8d3999b`, `d1bd4ab`, `501ff56` |
| 5 | Schema, transforms, stats | 4 | – | 0 | 0 | 0 | `358a1ff` |
| 6 | Stubs, probes, decision, cards | 6 | – | 0 | 0 | 0 | `e027e42` |
| 7 | Gemini client and real runs (v1) | 25 | – | 0 | 0 | 0 | `8a6cd93`, `111abdb`, `7112c41`, `7e4d140` |
| 8 | Real cards and README | 2 | – | 0 | 1 | 0 | `f3b7ab0` |
| 9 | CI rebuild and audit workflow | 2 | – | 0 | 1 | 0 | `39ca92d` (+ branch `ci-demo/edited-report`) |
| 10 | Docs, diagrams and review | 15 | – | 0 | 0 | 7 fixed, 1 rejected | `b4973ad`, `cf52eaa`, `ba4ca3c`, `6d255b1` |
| 11 | Harder set v2 + second-agent audit | 82 | – | 2 | 0 | 8 fixed | `2ff009a`, `cce1f07`, `2cc35d1`, `10727e7`, `fed25d6`, `ac73565`, `655de5f`, `7d3b92d`, `bce8c59`, `5860999`, `e1c2ddb` |

## Entries

<!-- Template: copy for each real correction or notable event.

### YYYY-MM-DD HH:MM: WO-n, short title
- **Asked:** what the work order or prompt said
- **Agent did:** what it produced
- **I changed:** the correction
- **Why:** the reason, and what would have gone wrong
- **Caught by:** my diff review / test / reviewer / hook
-->

### 2026-12-14: WO-3, labels assigned from the pair design
- **Asked:** the work order had the human label all 40 items and check each twin by hand.
- **Agent did:** prepared a blank `data/labels.jsonl` for the human to fill.
- **I changed:** told the agent to fill the labels itself (correct answer = pass, flawed twin = fail) and proceed; the by-hand one-defect check was replaced by the agent's single-replacement construction and printed diff.
- **Why:** this build assesses directing an agent, not the judges; perfect labels are not needed. Cost: P9 measures agreement with design intent, not an independent human reading (recorded in `data/README.md`).
- **Caught by:** my decision, not a defect.

### 2026-12-14: WO-0, guard blocked a command that named the git hook setting
- **Asked:** read the repo's guardrails at kickoff.
- **Agent did:** combined reading the hook files with a `git config` query for the hooks path.
- **I changed:** nothing. The guard blocked the whole command; the agent read the files with its file tool, and I enabled the git hook by hand. The same guard later blocked a log edit that quoted the setting's name, and the agent used its file tool instead.
- **Why:** the guard treats any mention of the hooks-path setting as a possible hook bypass, as intended.
- **Caught by:** hook (`.claude/hooks/guard_bash.sh`).

### 2026-12-14: WO-2, fixed inputs drafted, not written by the agent
- **Asked:** I told the agent to "complete missing fixed inputs".
- **Agent did:** stopped and said CLAUDE.md rule 3 makes the thresholds, pre-registration and stats oracle outside inputs. It drafted the first two into `docs/drafts/` and wrote `scripts/make_stats_oracle.py` for me to run in an isolated environment.
- **I changed:** reviewed, moved the drafts into place and generated the oracle myself.
- **Why:** an oracle computed by the agent would test its code against its own numbers.
- **Caught by:** the agent, against CLAUDE.md.

### 2026-12-14: WO-4, CLI test depended on the committed config
- **Asked:** stub-tested variant generation.
- **Agent did:** wrote a CLI test that relied on `config/audit.yaml` having `model: null`; it broke as soon as the generator model was set.
- **I changed:** the agent rewrote the test to use its own temporary config.
- **Why:** tests must use fixtures only (CLAUDE.md rule 1).
- **Caught by:** test.

### 2026-12-14: WO-8, smoke test would have run the real report
- **Asked:** implement `report`.
- **Agent did:** noticed before running the full suite that the smoke test still called `report` expecting "not implemented", which would now rewrite `reports/` and `README.md` from inside a test.
- **I changed:** the smoke test now checks `--help` instead.
- **Why:** tests must not write to the repository.
- **Caught by:** the agent, before running.

### 2026-12-14: WO-9, `git revert` silently did nothing
- **Asked:** show CI failing on an edited report, then revert.
- **Agent did:** put `-q` after the commit in `git revert`; git read it as a commit name and nothing was reverted. The agent saw HEAD had not moved, reran without `-q`, and only then pushed.
- **I changed:** nothing.
- **Why:** pushing the unreverted branch would have left CI red.
- **Caught by:** the agent, checking `git log`.

### 2026-12-14: WO-10, independent reviewer (fresh context, different model)
- **Asked:** the reviewer prompt in `docs/agent-workorders.md`, run by a separate Sonnet agent with read-only instructions.
- **Found:**
  1. `decide.py` compared `rate - noise >= min_excess` in binary floats, so an excess of exactly 0.10 (for example 3/20 − 1/20) read as 0.0999… and the probe passed instead of failing. `min_detectable_rate` overstated the bar the same way (0.20 instead of 0.15). **Fixed:** every threshold comparison allows 1e-9 slack; tests added.
  2. P9 returned Inconclusive whenever fail-class recall was under-exposed, hiding a measurably failing kappa (P9 is critical, so Not fit became Fit with conditions). **Fixed:** a failing kappa is Fail on its own; tests added.
- **Effect on committed results:** none; no judge or stub sat at either boundary.
- **Caught by:** reviewer.

### 2026-12-14: WO-10, `/code-review` (medium) on `src/judge_audit`
- **Found and fixed (a test for each):**
  - Transport errors (timeouts, dropped connections) escaped `GeminiJudge.judge`, aborting a paid run and discarding every response. Any failure of the API call is now a non-verdict (`api_error:<code>` or `api_error:transport`).
  - `GeminiGenerator` had no error handling; one API error lost the whole variant run. Now a rejected row with `api_error:<code>`.
  - A response with no `model_version` passed the swap check silently. It now fails the run, as CLAUDE.md rule 5 says; every committed response carries one.
  - Thresholds were validated with `strict=False`. Now strict.
  - The P0 interval is Wilson on a rounded count; the card now says it is approximate.
- **Rejected after a test:** "a model-version mismatch keeps paying for every queued call". `Executor.map` cancels pending futures when the exception closes its iterator, so at most the in-flight calls (concurrency 4) complete. The regression test stays.
- **Note:** the two `decide.py` defects above came from the reviewer; the agent folded them into the `/code-review` report rather than finding them there.
- **Caught by:** `/code-review`.

### 2026-12-14: Post-WO-10, independent second-agent audit (Antigravity)
- **Asked:** full repo review against the assessment brief, codebase, guardrails, ADRs and v2 readiness while v2 judge runs executed in parallel.
- **Found and fixed (`2cc35d1`, `10727e7`, `fed25d6`, tests first for code changes):**
  1. `ADR-001` line 19 still stated a missing `model_version` did not fail the run, contradicting the `b4973ad` fix. Reconciled.
  2. `cache_key` omits `policy.md` bytes, prompt file bytes and `max_output_tokens`. Rather than invalidating committed v1 and in-flight v2 caches, the boundary is now documented in `ADR-003` and `docs/04-limitations.md` (mitigated by per-dataset cache folders and versioned prompt filenames, with full content hashes on every card).
  3. `.claude/settings.json` `deny` omitted `Edit(./docs/03-preregistration.md)`, `Edit(./.env.*)` and `Write(...)` rules for all protected files. Closed.
  4. `docs/05-agent-operating-model.md` still listed manual item labelling under the human role without noting the WO-3 waiver. Reconciled.
  5. `AuditConfig.repeats` accepted any `int` while `probes.py` computes P0 over `r1..r3`. Constrained to `Literal[3]`.
  6. `decide.py` did not use `_above()` for `max_non_verdict_rate` and printed `n = {m.n}` even when low fail-class recall `n`, undefined kappa or undefined noise caused Inconclusive. Fixed with tests.
  7. `cli.py` emitted non-verdict notes in sha256 cache-key order rather than `(variant_id, repeat)` and retained the stale WO-1 docstring and dead `NOT_IMPLEMENTED_EXIT`. Fixed with test.
  8. `.github/workflows/audit.yml` interpolated `${{ inputs.judge }}` inline on `--gate` instead of via `env:`. Made consistent.
  - Also added an informational `## Diagnostic breakdown` section (`probes.compute_breakdown`, rendered only on datasets with non-standard `style` so v1 cards stay byte-for-byte identical) to slice v2 cards by `defect_type` and correct-answer `style`.
- **Caught by:** independent second-agent audit.

### 2026-12-14: WO-11, item set v2 runs and label findings
- **Asked:** a larger, harder item set (60 pairs, labels from the design, `gemini-3.8-flash` as generator), then all three judges on it.
- **Agent did:** wrote policy v2 and 60 pairs in six categories with 18 unusually styled correct answers; generated variants (q20 rejected in Vietnamese); ran the three judges. At my request it switched from sequential to parallel judge runs, stopping the sequential chain about 40 seconds in. The discarded flash-lite calls were lost by design, because nothing is written until a run completes.
- **Result:** all three judges Fit on v2. `gemini-4-carbon` failed two correct answers (q14, q34). Its rationales identified omissions under policy v2 rule 3 that the agent's design labels had missed.
- **I changed:** nothing. I decided to keep q14 and q34 as recorded label findings rather than relabel or rewrite them after seeing judge output, so v2 stays as it was fixed before the runs (`docs/04-limitations.md`).
- **Caught by:** the judge under audit (an example of why independent labels matter).
