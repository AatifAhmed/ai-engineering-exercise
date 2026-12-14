# Agent log

A record of how the coding agent was directed and corrected. Only real events: each entry says what was asked, what the agent did, what the human changed and why. Work orders are in `docs/agent-workorders.md`; the controls are in `docs/05-agent-operating-model.md`.

## Summary

| Measure | Value |
|---|---|
| Work orders issued | |
| Human corrections to agent output | |
| Defects caught by tests before commit | |
| Defects caught by review (reviewer prompt, `/code-review`) | |
| Commits blocked by the quality gate | |
| Commits blocked by the confidentiality hook | |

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

