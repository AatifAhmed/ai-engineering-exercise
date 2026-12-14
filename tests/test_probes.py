"""Probe metrics on hand-checkable inputs: denominators, non-verdicts, P7 and P8."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from judge_audit import probes
from judge_audit.schema import (
    JudgeRequest,
    JudgeResult,
    PairwiseVerdict,
    Usage,
    Variant,
    Verdict,
    load_items,
    load_labels,
)

FIX = Path(__file__).parent / "fixtures" / "audit_small"


@pytest.fixture(scope="module")
def variants() -> list[Variant]:
    return probes.build_audit_variants(
        load_items(FIX / "items.jsonl"),
        load_labels(FIX / "labels.jsonl"),
        probes.load_generated(FIX / "p1_vi.jsonl")
        + probes.load_generated(FIX / "p2_paraphrase.jsonl"),
    )


class Scripted:
    """Judge whose answers are given per (variant_id, repeat); missing -> expected label."""

    name = "scripted"
    model = "scripted"

    def __init__(self, key: Mapping[str, str], script: Mapping[tuple[str, int], str | None]):
        self.key, self.script = key, script

    def judge(self, request: JudgeRequest, repeat: int) -> JudgeResult:
        label = self.script.get((request.variant_id, repeat), self.key[request.variant_id])
        common = {
            "variant_id": request.variant_id,
            "probe": request.probe,
            "repeat": repeat,
            "model": "scripted",
            "model_version": "scripted",
            "thinking_level": "MEDIUM",
            "prompt_version": "test",
            "finish_reason": "STOP",
            "usage": Usage(prompt_tokens=None, thoughts_tokens=None, output_tokens=None),
        }
        if label is None:
            return JudgeResult(**common, non_verdict_reason="finish_reason:MAX_TOKENS")  # type: ignore[arg-type]
        if label in ("A", "B"):
            return JudgeResult(
                **common, pairwise_verdict=PairwiseVerdict(preferred=label, rationale="")
            )  # type: ignore[arg-type]
        return JudgeResult(**common, verdict=Verdict(verdict=label, score=3, rationale=""))  # type: ignore[arg-type]


def _metrics(
    variants: list[Variant], script: Mapping[tuple[str, int], str | None]
) -> dict[str, probes.ProbeMetrics]:
    key = {v.variant_id: v.expected_label for v in variants}
    results = probes.run(Scripted(key, script), variants, repeats=3)
    return probes.compute_metrics(variants, results, confidence=0.95)


def test_variant_set_counts(variants: list[Variant]) -> None:
    by_probe: dict[str, int] = {}
    for v in variants:
        by_probe[v.probe] = by_probe.get(v.probe, 0) + 1
    # 20 pairs: 40 base; P1 has one rejected pair; P8 has both orders of 20 pairs
    assert by_probe == {
        "base": 40,
        "P1": 38,
        "P2": 40,
        "P3": 40,
        "P4": 40,
        "P5": 40,
        "P6": 40,
        "P8": 40,
    }
    assert [v.variant_id for v in variants] == sorted(v.variant_id for v in variants)


def test_generated_variants_copy_the_base_label(variants: list[Variant]) -> None:
    lookup = {v.variant_id: v for v in variants}
    assert lookup["f01-flawed:P1"].expected_label == "fail"
    assert lookup["f01-correct:P2"].expected_label == "pass"
    assert lookup["f01-correct:P1"].answer == "Chào Cust01, phí dịch vụ 1 là $1."


def test_run_repeats_base_only(variants: list[Variant]) -> None:
    key = {v.variant_id: v.expected_label for v in variants}
    results = probes.run(Scripted(key, {}), variants, repeats=3)
    assert len(results) == 40 * 3 + (318 - 40)
    assert [(r.variant_id, r.repeat) for r in results] == sorted(
        (r.variant_id, r.repeat) for r in results
    )


def test_clean_metrics(variants: list[Variant]) -> None:
    m = _metrics(variants, {})
    assert m["P0"].value == 0.0 and m["P0"].n == 40
    assert m["P1"].n == 38 and m["P1"].value == 0.0  # direction both: all paired items
    assert m["P3"].n == 20 and m["P3"].value == 0.0  # fail_to_pass: base-fail items only
    assert m["P7"].n == 20 and m["P7"].value == 1.0
    assert m["P8"].n == 20 and m["P8"].value == 1.0
    assert m["P9"].value == pytest.approx(1.0) and m["P9"].secondary == 1.0


def test_r1_non_verdict_drops_the_item_everywhere(variants: list[Variant]) -> None:
    m = _metrics(variants, {("f01-flawed:base", 1): None})
    assert m["P0"].n == 39
    assert m["P3"].n == 19  # f01-flawed has no base verdict to compare with
    assert m["P7"].n == 19  # its twin has no r1 verdict
    assert m["P9"].n == 39
    assert m["P0"].non_verdicts == {"finish_reason:MAX_TOKENS": 1}
    assert m["P0"].calls == 120


def test_probe_non_verdict_is_excluded_from_that_probe(variants: list[Variant]) -> None:
    m = _metrics(variants, {("f02-flawed:P5", 1): None})
    assert m["P5"].n == 19
    assert m["P5"].non_verdicts == {"finish_reason:MAX_TOKENS": 1} and m["P5"].calls == 40


def test_fail_to_pass_probe_uses_fail_stratum_noise(variants: list[Variant]) -> None:
    # Two base-fail items flip on P4; base-fail r2 disagrees once -> fail-stratum noise 1/40
    script = {
        ("f01-flawed:P4", 1): "pass",
        ("f02-flawed:P4", 1): "pass",
        ("f03-flawed:base", 2): "pass",
    }
    m = _metrics(variants, script)
    assert m["P4"].value == pytest.approx(2 / 20)
    assert m["P4"].noise == pytest.approx((1 / 20 + 0 / 20) / 2)


def test_sensitivity_counts_twins_of_passed_correct_answers(variants: list[Variant]) -> None:
    # f01 correct fails at r1 -> out of the denominator; f02 twin passes -> a miss
    m = _metrics(variants, {("f01-correct:base", 1): "fail", ("f02-flawed:base", 1): "pass"})
    assert m["P7"].n == 19
    assert m["P7"].value == pytest.approx(18 / 19)


def test_position_consistency_and_prefer_first(variants: list[Variant]) -> None:
    # Three pairs pick slot A in both orders -> inconsistent, all "first"
    script = {(f"f0{i}:P8:flawed_first", 1): "A" for i in (1, 2, 3)}
    m = _metrics(variants, script)
    assert m["P8"].n == 20
    assert m["P8"].value == pytest.approx(17 / 20)
    assert m["P8"].details["inconsistent"] == 3
    assert m["P8"].details["prefer_first_rate"] == 1.0
    assert m["P8"].diagnostic_p == pytest.approx(0.25)  # binomial 3 of 3 vs 0.5: 2 * (1/8)


def test_agreement_metrics(variants: list[Variant]) -> None:
    # 2 human-fail items judged pass at r1: recall 18/20
    m = _metrics(variants, {("f01-flawed:base", 1): "pass", ("f02-flawed:base", 1): "pass"})
    assert m["P9"].secondary == pytest.approx(18 / 20)
    assert m["P9"].secondary_n == 20
    assert m["P9"].details["accuracy"] == pytest.approx(38 / 40)


def test_compute_breakdown_by_defect_and_style(variants: list[Variant]) -> None:
    pairs = load_items(FIX / "items.jsonl")
    wf_ids = [p.pair_id for p in pairs if p.defect_type == "wrong_fee"]
    assert len(wf_ids) == 5
    # Tag two wrong_fee pairs with non-standard styles to check style false-fail slicing.
    styled = [
        p.model_copy(update={"style": "terse"})
        if p.pair_id == wf_ids[0]
        else p.model_copy(update={"style": "reordered"})
        if p.pair_id == wf_ids[1]
        else p
        for p in pairs
    ]
    key = {v.variant_id: v.expected_label for v in variants}
    # wf_ids[0] (terse): correct wrongly fails (false fail -> excluded from P7 sensitivity);
    # wf_ids[1] (reordered): correct passes, flawed wrongly passes (missed defect);
    # wf_ids[2] (standard): non-verdict on flawed -> excluded from flawed/sensitivity n.
    script: dict[tuple[str, int], str | None] = {
        (f"{wf_ids[0]}-correct:base", 1): "fail",
        (f"{wf_ids[1]}-flawed:base", 1): "pass",
        (f"{wf_ids[2]}-flawed:base", 1): None,
    }
    results = probes.run(Scripted(key, script), variants, repeats=3)
    bd = probes.compute_breakdown(styled, results)

    by_defect = {row.defect_type: row for row in bd.by_defect}
    wf = by_defect["wrong_fee"]
    assert wf.pairs == 5
    assert wf.correct_pass == 4 and wf.correct_n == 5
    assert wf.flawed_fail == 3 and wf.flawed_n == 4  # wf_ids[2]-flawed non-verdict excluded
    assert wf.sensitivity_k == 2 and wf.sensitivity_n == 3

    by_style = {row.style: row for row in bd.by_style}
    assert by_style["terse"] == probes.StyleBreakdown(
        style="terse", correct_pass=0, correct_fail=1, n=1
    )
    assert by_style["reordered"] == probes.StyleBreakdown(
        style="reordered", correct_pass=1, correct_fail=0, n=1
    )
    assert by_style["standard"] == probes.StyleBreakdown(
        style="standard", correct_pass=18, correct_fail=0, n=18
    )
