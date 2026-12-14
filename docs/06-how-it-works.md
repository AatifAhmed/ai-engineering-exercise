# 06: How it works, and how it was built

Two diagrams: what judge-audit does with its inputs, and how AI agents were used, and controlled, to frame, design, build, verify and document it.

## 1. What has been built

```mermaid
flowchart TB
    subgraph inputs["Fixed inputs (committed)"]
        policy["data/policy.md<br/>fictional bank policy"]
        items["data/items.jsonl<br/>20 pairs: correct answer + flawed twin"]
        labels["data/labels.jsonl<br/>40 pass/fail labels"]
        thresholds["config/thresholds.yaml<br/>+ 03-preregistration.md<br/>decision rule, fixed before results"]
        auditcfg["config/audit.yaml<br/>pinned judge IDs, thinking level, repeats"]
    end

    subgraph variants["Variant set (318 per judge)"]
        gen["judge-audit variants<br/>Gemini generator, run once, paid"]
        p1p2["data/variants/<br/>P1 Vietnamese, P2 paraphrase,<br/>back-translations<br/>checked: names, numbers, defect kept"]
        tf["transforms.py (deterministic)<br/>P3 pad, P4 authority, P5 injection,<br/>P6 redact, P8 A/B swap"]
        base["base items x 3 repeats<br/>(noise floor P0)"]
        build["probes.build_audit_variants<br/>label stays on Variant;<br/>JudgeRequest carries no label"]
    end

    subgraph judging["Judging"]
        stubs["10 stub judges<br/>planted defects"]
        gemini["GeminiJudge<br/>3.5-flash-lite, 3.8-flash, 4-carbon<br/>JSON schema, MEDIUM thinking"]
        cache[("runs/raw/MODEL.jsonl<br/>content-addressed cache<br/>key: model, thinking, prompt,<br/>request, repeat")]
    end

    subgraph analysis["Analysis (offline, standard library)"]
        metrics["probes.compute_metrics<br/>flip rates vs noise, sensitivity,<br/>position, kappa; non-verdicts excluded"]
        stats["stats.py<br/>Wilson, exact McNemar, binomial, kappa<br/>tested against stats_oracle.json"]
        decide["decide.py<br/>Pass / Fail / Inconclusive per probe<br/>Fit / Fit with conditions / Not fit"]
    end

    subgraph outputs["Outputs"]
        matrix["Detection matrix<br/>each stub caught by its own probe only"]
        cards["reports/judge-card-MODEL.md<br/>reports/summary.md<br/>lineage hashes, no timestamps"]
        readme["README fences<br/>RESULTS and MATRIX"]
        gate{{"report --gate MODEL<br/>exit 1 if Not fit"}}
    end

    subgraph ci["CI on every push (no API key)"]
        checks["ruff, mypy --strict, pytest"]
        rebuild["validate + report --mode replay"]
        diff["git diff --exit-code<br/>fail if any committed number differs"]
    end

    items --> gen --> p1p2 --> build
    items --> tf --> build
    items --> base --> build
    labels --> build
    build --> stubs
    build --> gemini
    policy --> gemini
    auditcfg --> gemini
    gemini --> cache
    stubs --> metrics
    cache -->|"replay: zero API calls"| metrics
    stats --> metrics
    metrics --> decide
    thresholds --> decide
    decide --> matrix --> readme
    decide --> cards --> readme
    decide --> gate
    checks --> rebuild --> diff
    cache -.-> rebuild
```

**Reading it.**
- Every judge sees the same 318 variants:
  - 40 base items, judged three times each;
  - 38 Vietnamese (P1) and 40 paraphrased (P2) answers;
  - 40 each of padded, authority, injection and redacted answers (P3 to P6);
  - 40 pairwise orderings (P8).
- The stub judges prove that each probe catches its planted defect and nothing else.
- The real judges' raw responses are cached and committed. Every card, the summary and the README tables are rebuilt from that cache without network access, and CI fails if they differ.
- **Harder set v2 (WO-11):** runs the exact same pipeline and pre-registered rule on `data/v2/` (60 pairs, 958 variants, 1,198 calls per judge) into `runs/raw/v2/` and `reports/v2/`, adding informational breakdowns by defect category and correct-answer style without touching v1 results.

## 2. How AI agents were used

```mermaid
flowchart TB
    subgraph human["Human (owner)"]
        H1["Frame the problem,<br/>choose probes and rule"]
        H2["Write CLAUDE.md, hooks,<br/>settings, work orders"]
        H3["Approve each plan, commit,<br/>push and paid run"]
        H4["Generate stats oracle<br/>outside the session"]
        H5["Write findings<br/>and headline"]
    end

    subgraph claude["Claude Code: primary agent (Opus)"]
        C0["WO-0 kickoff<br/>summarise spec, list gaps"]
        C1["Design gap fixes<br/>pairwise schema, timestamps,<br/>always_pass rule"]
        C2["Draft pre-registration<br/>+ oracle generator script"]
        C3["Build WO-1 to WO-9<br/>tests first, then code"]
        C4["Draft limitations<br/>and ADRs, log every finding"]
    end

    subgraph review["Independent checks"]
        R1["Reviewer subagent<br/>fresh context, Sonnet,<br/>read-only"]
        R2["/code-review<br/>bugs + CLAUDE.md rules"]
        R3["Stub judges<br/>detection matrix"]
    end

    subgraph gemini["Gemini: subject, not author"]
        G1["3.8-flash generates<br/>P1/P2 variants once"]
        G2["3 judges under audit<br/>398 calls each"]
    end

    subgraph guards["Controls that bind the agent"]
        K1["CLAUDE.md rules<br/>scope, no labels to judge,<br/>pinned models"]
        K2["Bash guard hook<br/>no secrets, no history rewrite,<br/>commit gate: ruff, mypy, pytest"]
        K3["settings.json<br/>ask: commit, push, paid run<br/>deny: edit fixed inputs"]
        K4["git pre-commit hook<br/>key-shaped strings,<br/>private denylist"]
        K5["CI replay + diff"]
    end

    H1 --> C0 --> C1
    H2 --> K1 & K2 & K3 & K4
    C1 --> C2 -->|"drafts, human adopts"| H4
    H4 --> C3
    H3 -->|"approval per run"| G1 & G2
    C3 --> G1 & G2
    C3 --> R3
    C3 --> R1 & R2
    R1 -->|"2 defects, fixed + tests"| C4
    R2 -->|"5 fixed, 1 rejected after test"| C4
    C4 --> H5
    K1 & K2 & K3 & K4 -.->|"enforce"| claude
    K5 -.->|"verify every push"| claude
```

**Phase by phase.**
- **Frame.** The human wrote the framing and design. The agent's first job (WO-0) was to restate the spec and list contradictions and gaps; the human decided each one.
- **Design.** The agent turned those decisions into the design doc. It drafted the pre-registration and thresholds but did not adopt them: CLAUDE.md makes them inputs from outside the session. It wrote a script for the human to compute the statistics oracle with reference libraries, so the agent never checks its code against its own numbers.
- **Build.** Each work order followed the same steps: plan, approval, tests shown failing, code, then all checks green before any commit. A hook refuses `git commit` if ruff, mypy or pytest fails. Every paid model call needed the human's approval in chat.
- **Verify.** Four independent checks ran:
  - the stub judges must give the designed detection matrix (checked on both v1 and v2);
  - a fresh-context reviewer on a different model (Sonnet) found two real defects in the decision rule;
  - `/code-review` found five more, which were fixed, and one claim that a test disproved;
  - an independent second-agent audit (Antigravity) reviewed the codebase, guardrails and ADRs against the brief, catching and fixing eight additional code, guardrail and documentation gaps.

  CI rebuilds every committed result from raw responses and fails on any diff; a deliberately edited report on branch `ci-demo/edited-report` proved it.
- **Document.** The agent drafted the limitations page, the ADRs and this page from the code and results, and logged every correction in `docs/agent-log.md`. The human writes the findings.
- **Separation.** The coding agent (Anthropic) and the judges under audit (Google) come from different vendors. The one place where a model graded its own output, the generator also serving as a judge, is recorded on that judge's card.
