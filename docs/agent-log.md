# Agent log

A record of how the coding agent was directed and corrected. Only real events: each entry says what was asked, what the agent did, what the human changed and why. Work orders are in `docs/agent-workorders.md`; the controls are in `docs/05-agent-operating-model.md`.

## Summary

| Measure | Value |
|---|---|
| Work orders issued | |
| Human corrections to agent output | |
| Defects caught by tests before commit | |
| Defects caught by review (reviewer prompt, `/code-review`) | 7 fixed, 1 rejected after a test (see WO-10 entries) |
| Commits blocked by the quality gate | 0 |
| Commits blocked by the confidentiality hook | 0 |

## Per step

| WO | Step | Minutes | Prompts | Corrections | Caught by tests | Caught by review | Commit(s) |
|---|---|---|---|---|---|---|---|
| 1 | Scaffold and CI | | | | | | |
| 2 | Pre-registration | | | | | | |
| 3 | Item set | | | | | | |
| 4 | Variants | | | | | | |
| 5 | Schema, transforms, stats | | | | | | |
| 6 | Stubs, probes, decision, cards | | | | | | |
| 7 | Gemini client and real runs | | | | | | |
| 8 | Real cards and README | | | | | | |
| 9 | CI rebuild and audit workflow | | | | | | |
| 10 | Docs and review | | | | | | |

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

