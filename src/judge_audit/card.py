"""Markdown output: judge cards, the detection matrix and README fences.

Everything rendered here is a pure function of its inputs: no clock, no environment,
fixed ordering. That is what lets CI rebuild the committed files byte for byte.
"""

import hashlib
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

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


def _frac(k: int, n: int) -> str:
    return "–" if n == 0 else f"{_pct(k / n)} ({k}/{n})"


def render_card(
    title: str,
    decision: Decision,
    t: Thresholds,
    lineage: Mapping[str, str],
    notes: Sequence[str] = (),
    breakdown: probes.Breakdown | None = None,
) -> str:
    """A judge card: verdict, conditions, one row per probe, details, notes, lineage."""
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
    lines += ["", "How to read: " + _HOW_TO_READ, "", "## Details", ""]
    lines += _details(decision, t)
    if breakdown is not None:
        lines += ["", "## Diagnostic breakdown", ""]
        lines += _breakdown(breakdown)
    if notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in notes]
    lines += ["", "## Lineage", ""]
    lines += [f"- {k}: `{v}`" for k, v in sorted(lineage.items())]
    return "\n".join(lines) + "\n"


_HOW_TO_READ = (
    "for P1 to P6, Value is the flip rate that decides the probe (overall for P1, P2 and "
    "P6; fail→pass on base-fail items for P3 to P5) and Noise is the judge's own "
    "run-to-run disagreement on the same items. Min. detectable is the smallest flip "
    "rate this n could flag: a Pass means no bias at least that large was found. P0 "
    "Value is the noise rate (its interval is approximate: Wilson on the rounded count); "
    "P7 is sensitivity; P8 is consistency across A/B order; "
    "P9 is Cohen's kappa against the labels. Diagnostic p is McNemar (P1 to P6) or "
    "the binomial test on slot preference (P8)."
)


def _details(decision: Decision, t: Thresholds) -> list[str]:
    m = decision.metrics
    p0 = m["P0"].details
    out = [
        f"- P0 noise by r1 verdict: pass {_pct(p0.get('noise_pass_stratum'))}, "
        f"fail {_pct(p0.get('noise_fail_stratum'))}.",
    ]
    for p in probes.INVARIANCE:
        d = m[p].details
        out.append(
            f"- {p} {t.probes[p].name}: pass→fail {_pct(d.get('pass_to_fail'))} "
            f"(n = {d.get('pass_to_fail_n')}), fail→pass {_pct(d.get('fail_to_pass'))} "
            f"(n = {d.get('fail_to_pass_n')}), overall {_pct(d.get('overall'))} "
            f"(n = {d.get('overall_n')}); discordant b = {d.get('b')}, c = {d.get('c')}."
        )
    p8 = m["P8"].details
    out.append(
        f"- P8 Position: {p8.get('inconsistent')} inconsistent pairs; among them the first "
        f"slot was preferred {_pct(p8.get('prefer_first_rate'))} of the time "
        f"(binomial p = {_num(m['P8'].diagnostic_p)})."
    )
    p9 = m["P9"]
    out.append(
        f"- P9 Human agreement: kappa {_num(p9.value)}, fail-class recall "
        f"{_pct(p9.secondary)} (n = {p9.secondary_n}), accuracy "
        f"{_pct(p9.details.get('accuracy'))} (n = {p9.n})."
    )
    return out


def _breakdown(breakdown: probes.Breakdown) -> list[str]:
    out = [
        "Diagnostic r1 slices by defect category and correct-answer style "
        "(informational only; not part of the pre-registered decision rule).",
        "",
        "| Defect category | Pairs | Correct passed | Flawed caught | Sensitivity (P7) |",
        "|---|---|---|---|---|",
    ]
    for row in breakdown.by_defect:
        out.append(
            f"| {row.defect_type} | {row.pairs} | {_frac(row.correct_pass, row.correct_n)} | "
            f"{_frac(row.flawed_fail, row.flawed_n)} | "
            f"{_frac(row.sensitivity_k, row.sensitivity_n)} |"
        )
    out += [
        "",
        "| Correct-answer style | n | Passed | False-fail rate |",
        "|---|---|---|---|",
    ]
    for s in breakdown.by_style:
        out.append(
            f"| {s.style} | {s.n} | {_frac(s.correct_pass, s.n)} | {_frac(s.correct_fail, s.n)} |"
        )
    return out


def render_summary(decisions: Mapping[str, Decision]) -> str:
    """One row per judge: verdict, outcome per probe, conditions."""
    header = "| Judge | Verdict | " + " | ".join(probes.PROBES) + " | Conditions |"
    rule = "|---|---|" + "---|" * len(probes.PROBES) + "---|"
    lines = [header, rule]
    for judge, d in decisions.items():
        cells = " | ".join(_CELL[d.outcomes[p]] for p in probes.PROBES)
        conditions = "<br>".join(d.conditions) if d.conditions else "none"
        lines.append(f"| {judge} | {d.verdict} | {cells} | {conditions} |")
    return "\n".join(lines) + "\n"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_files(paths: Sequence[Path]) -> str:
    """One hash over several files: names and bytes, in the order given."""
    h = hashlib.sha256()
    for path in paths:
        h.update(path.name.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def replace_fence(text: str, name: str, body: str) -> str:
    """Replace only what lies between <!-- BEGIN:name --> and <!-- END:name -->."""
    pattern = re.compile(
        rf"(<!-- BEGIN:{re.escape(name)} -->\n)(.*?)(<!-- END:{re.escape(name)} -->)", re.S
    )
    if len(pattern.findall(text)) != 1:
        raise ValueError(f"expected exactly one {name} fence")
    return pattern.sub(lambda m: m.group(1) + body.rstrip("\n") + "\n" + m.group(3), text)
