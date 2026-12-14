# 05: Agent operating model

How the coding agent was used and controlled in this repository. The aim was the control posture an enterprise would expect from any contributor who writes code fast and can be wrong: clear scope, least privilege, independent checks and a full audit trail.

## Roles

| The human | The agent |
|---|---|
| Frames the problem, chooses the probes and the decision rule | Scaffolds the project, CI and config |
| Writes the policy facts and the defect in each flawed answer | Drafts questions and answers to that spec |
| Labels all 40 items and checks each flawed twin has one defect *(planned; waived in WO-3 in favour of design-intent labels and diff review — logged in `docs/agent-log.md` and `docs/04-limitations.md`)* | Writes transforms, statistics and report code, tests first |
| Supplies statistics test values from independent reference libraries, spot-checked by hand | Implements against those values without changing them |
| Approves every live (paid) run, reads every diff, approves every commit and push | Runs lint, types and tests before reporting done; makes each commit and push only after the human approves it |
| Writes the findings and limitations | Drafts docs from the code for the human to edit |

## Controls

| Control | Risk it addresses | How it is enforced | Evidence |
|---|---|---|---|
| Scoped work orders | Agent drifts, over-builds or refactors unrelated code | One work order per step with scope, out-of-scope and acceptance check | `docs/agent-workorders.md` |
| Plan before code | Misunderstood requirements | Agent restates and plans; human approves first | Agent log entries |
| Tests first for pure logic | Plausible but wrong logic | Failing tests shown before implementation | Commit order, test files |
| Independent test values | Agent "proves" its own code with its own numbers | Expected values from established libraries (statsmodels, scipy, scikit-learn), computed outside the build session, cross-checked against the spec formulas and spot-checked by the human; file is read-only to the agent | `tests/fixtures/stats_oracle.json`, `.claude/settings.json` |
| Quality gate on commit | Broken code committed | Hook blocks `git commit` unless ruff, mypy and pytest pass | `.claude/hooks/guard_bash.sh` |
| Pre-registered decision rule | Thresholds tuned to the results | Rule committed before any judge code; read-only to the agent | `git log config/thresholds.yaml` |
| Least privilege on secrets | Key leakage, agent billing against the key | Key lives outside the repo; agent cannot read it, print env vars or reference the file except through `uv run --env-file` | `.claude/settings.json`, `.claude/hooks/guard_bash.sh` |
| Human approval for spend and publication | Unapproved cost, unreviewed commits | `ask` rules for live runs, commits, pushes and tags | `.claude/settings.json` |
| Confidentiality | Secrets or confidential text entering a public repo | Git pre-commit hook blocks env files and key-shaped strings; an optional private denylist outside the repo adds terms to block | `.githooks/pre-commit` |
| No history rewriting | Evidence altered after the fact | Force-push, rebase, hard reset, tag deletion and `--no-verify` are denied | `.claude/settings.json`, hook |
| Independent review | Author blind spots | Fresh-context reviewer prompt plus `/code-review`; findings recorded | `docs/agent-log.md` |
| Reproducibility | Results that cannot be checked | Raw responses committed; CI rebuilds every report and fails on any diff | `.github/workflows/ci.yml` |
| Vendor separation | A model grading its own family | Coding agent and judges under audit come from different vendors | `docs/02-design.md` |
| Same rules for every agent | A backup agent ignoring the rules | `AGENTS.md` links to `CLAUDE.md` | Repository root |

## What the agent was never allowed to do

- Read or print the API key, or read the private planning folder
- Edit the pre-registered thresholds, the pre-registration document or the statistics test values
- Commit, push or tag without the human's approval, or bypass hooks
- Run a paid model call without the human's approval
- Rewrite history

## Limits of these controls

The hooks and permissions bind Claude Code. A different agent reads the same rules through `AGENTS.md` but may not enforce them; the git pre-commit hook and CI still apply to every commit. The optional denylist check is only as complete as the list.
