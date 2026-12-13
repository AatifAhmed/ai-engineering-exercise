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
