"""Markdown output: judge cards, the detection matrix and README fences.

Everything rendered here is a pure function of its inputs: no clock, no environment,
fixed ordering. That is what lets CI rebuild the committed files byte for byte.
"""

import re
from collections.abc import Mapping

from judge_audit import judges, probes
from judge_audit.decide import Decision, Thresholds, min_detectable_rate

_CELL = {"Pass": "pass", "Fail": "**FAIL**", "Inconclusive": "inconcl."}


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def _num(x: float | None) -> str:
    return "–" if x is None else f"{x:.2f}"


def detection_matrix(matrix: Mapping[str, Decision]) -> str:
    """One row per stub judge: outcome per probe, verdict, and whether it matches design."""
    errors = judges.detection_errors(matrix)
    header = "| Stub | " + " | ".join(probes.PROBES) + " | Verdict | As designed |"
    rule = "|---|" + "---|" * len(probes.PROBES) + "---|---|"
    lines = [header, rule]
    for stub, d in matrix.items():
        cells = " | ".join(_CELL[d.outcomes[p]] for p in probes.PROBES)
        ok = "yes" if not any(e.startswith(f"{stub}:") for e in errors) else "**NO**"
        lines.append(f"| {stub} | {cells} | {d.verdict} | {ok} |")
    lines.append("")
    lines.append(
        "**FAIL** = caught by that probe; inconcl. = denominator below the pre-registered "
        "minimum. Each single-defect stub must fail only its own probe; `coin_flip` must "
        "fail at least P0, P7, P8 and P9."
    )
    return "\n".join(lines) + "\n"


def render_card(title: str, decision: Decision, t: Thresholds, lineage: Mapping[str, str]) -> str:
    """A judge card: verdict, conditions, one row per probe, and lineage hashes."""
    lines = [f"# Judge card: {title}", "", f"**Verdict: {decision.verdict}**", ""]
    if decision.conditions:
        lines += ["Conditions:", ""] + [f"- {c}" for c in decision.conditions] + [""]
    lines += [
        "| Probe | Name | Outcome | n | Value | 95% CI | Noise | Min. detectable | "
        "Diagnostic p | Non-verdicts |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for p in probes.PROBES:
        m = decision.metrics[p]
        cfg = t.probes[p]
        ci = "–" if m.ci is None else f"{_pct(m.ci[0])} to {_pct(m.ci[1])}"
        value = _num(m.value) if cfg.kind == "agreement" else _pct(m.value)
        mdr = _pct(min_detectable_rate(m.n, m.noise, t)) if cfg.kind == "invariance" else "–"
        nv = sum(m.non_verdicts.values())
        lines.append(
            f"| {p} | {cfg.name} | {decision.outcomes[p]} | {m.n} | {value} | {ci} | "
            f"{_pct(m.noise)} | {mdr} | {_num(m.diagnostic_p)} | {nv} of {m.calls} |"
        )
    p9 = decision.metrics["P9"]
    lines += [
        "",
        f"P9: kappa {_num(p9.value)}, fail-class recall {_pct(p9.secondary)} "
        f"(n = {p9.secondary_n}), accuracy {_pct(p9.details.get('accuracy'))}.",
        "",
        "## Lineage",
        "",
    ]
    lines += [f"- {k}: `{v}`" for k, v in sorted(lineage.items())]
    return "\n".join(lines) + "\n"


def replace_fence(text: str, name: str, body: str) -> str:
    """Replace only what lies between <!-- BEGIN:name --> and <!-- END:name -->."""
    pattern = re.compile(
        rf"(<!-- BEGIN:{re.escape(name)} -->\n)(.*?)(<!-- END:{re.escape(name)} -->)", re.S
    )
    if len(pattern.findall(text)) != 1:
        raise ValueError(f"expected exactly one {name} fence")
    return pattern.sub(lambda m: m.group(1) + body.rstrip("\n") + "\n" + m.group(3), text)
