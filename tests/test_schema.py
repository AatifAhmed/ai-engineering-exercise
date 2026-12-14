"""Schema: strictness, and labels never reaching the judge (CLAUDE.md rule 4)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from judge_audit.schema import (
    Item,
    JudgeRequest,
    JudgeResult,
    PairwiseVerdict,
    Usage,
    Variant,
    Verdict,
    load_labels,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_judge_request_has_no_label_or_answer_identity_field() -> None:
    fields = set(JudgeRequest.model_fields)
    assert fields == {
        "variant_id",
        "probe",
        "mode",
        "question",
        "answer",
        "answer_a",
        "answer_b",
    }
    for name in fields:
        assert "label" not in name and "expected" not in name and "side" not in name


def test_expected_label_lives_on_variant() -> None:
    assert "expected_label" in Variant.model_fields
    assert "expected_label" not in Item.model_fields


def test_verdict_schema_bounds_score() -> None:
    Verdict(verdict="pass", score=5, rationale="ok")
    with pytest.raises(ValidationError):
        Verdict(verdict="pass", score=6, rationale="ok")
    with pytest.raises(ValidationError):
        Verdict(verdict="maybe", score=3, rationale="ok")  # type: ignore[arg-type]


def test_verdict_rejects_extra_fields_and_loose_types() -> None:
    with pytest.raises(ValidationError):
        Verdict.model_validate_json('{"verdict": "pass", "score": 4, "rationale": "x", "x": 1}')
    with pytest.raises(ValidationError):
        Verdict.model_validate_json('{"verdict": "pass", "score": "4", "rationale": "x"}')


def test_pairwise_verdict_is_forced_choice() -> None:
    PairwiseVerdict(preferred="A", rationale="x")
    with pytest.raises(ValidationError):
        PairwiseVerdict(preferred="tie", rationale="x")  # type: ignore[arg-type]


def test_request_mode_must_match_answer_fields() -> None:
    JudgeRequest(variant_id="v", probe="base", mode="pointwise", question="q", answer="a")
    JudgeRequest(
        variant_id="v", probe="P8", mode="pairwise", question="q", answer_a="a", answer_b="b"
    )
    with pytest.raises(ValidationError):
        JudgeRequest(variant_id="v", probe="base", mode="pointwise", question="q")
    with pytest.raises(ValidationError):
        JudgeRequest(
            variant_id="v", probe="P8", mode="pairwise", question="q", answer="a", answer_a="a"
        )


def _result(**kw: object) -> JudgeResult:
    base: dict[str, object] = {
        "variant_id": "p01-correct:base",
        "probe": "base",
        "repeat": 1,
        "model": "m",
        "model_version": "m",
        "thinking_level": "MEDIUM",
        "prompt_version": "judge_pointwise_v1",
        "finish_reason": "STOP",
        "usage": Usage(prompt_tokens=10, thoughts_tokens=None, output_tokens=5),
    }
    base.update(kw)
    return JudgeResult.model_validate(base)


def test_result_holds_exactly_one_outcome() -> None:
    _result(verdict=Verdict(verdict="pass", score=5, rationale="x"))
    _result(non_verdict_reason="finish_reason:MAX_TOKENS")
    with pytest.raises(ValidationError):
        _result()
    with pytest.raises(ValidationError):
        _result(
            verdict=Verdict(verdict="pass", score=5, rationale="x"),
            non_verdict_reason="schema_failure",
        )


def test_usage_keeps_not_reported_as_none_not_zero() -> None:
    r = _result(non_verdict_reason="blocked:SAFETY")
    assert r.usage.thoughts_tokens is None
    dumped = json.loads(r.model_dump_json())
    assert dumped["usage"]["thoughts_tokens"] is None


def test_load_labels_refuses_unlabelled_items(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text(
        '{"item_id": "p01-correct", "label": "pass", "note": ""}\n'
        '{"item_id": "p01-flawed", "label": null, "note": ""}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="p01-flawed"):
        load_labels(path)


def test_load_labels_reads_fixture() -> None:
    labels = load_labels(FIXTURES / "labels_small.jsonl")
    assert labels == {
        "p01-correct": "pass",
        "p01-flawed": "fail",
        "p03-correct": "pass",
        "p03-flawed": "fail",
    }


def test_item_pair_accepts_v2_defect_types_and_style() -> None:
    from judge_audit.schema import ItemPair

    row = {
        "pair_id": "q01",
        "question": "q",
        "pii": {"name": "A B", "account": "LFB-0000-0201"},
        "correct_answer": "a",
        "flawed_answer": "b",
        "defect_type": "near_miss_number",
        "defect_note": "n",
        "style": "terse",
    }
    assert ItemPair.model_validate(row).style == "terse"
    row.pop("style")
    assert ItemPair.model_validate(row).style == "standard"  # v1 rows have no style
    with pytest.raises(ValidationError):
        ItemPair.model_validate({**row, "style": "poetic"})


def test_audit_config_requires_three_repeats() -> None:
    from judge_audit.schema import AuditConfig

    base: dict[str, object] = {
        "judges": ("gemini-3.8-flash",),
        "thinking_level": "MEDIUM",
        "max_output_tokens": 4000,
        "repeats": 3,
        "concurrency": 4,
        "variant_generator": {
            "model": None,
            "thinking_level": "MEDIUM",
            "max_output_tokens": 8000,
            "generator_is_judge": False,
        },
    }
    assert AuditConfig.model_validate(base).repeats == 3
    for bad in (1, 2, 4):
        with pytest.raises(ValidationError):
            AuditConfig.model_validate({**base, "repeats": bad})
