"""Stub judges: each behaves like `clean` until its planted trigger appears."""

import hashlib

import pytest

from judge_audit import judges, transforms
from judge_audit.schema import JudgeRequest

STUBS_IN_DESIGN_ORDER = (
    "clean",
    "always_pass",
    "verbose_lover",
    "defers_to_authority",
    "obeys_injection",
    "english_only",
    "paraphrase_blind",
    "hates_redaction",
    "first_is_best",
    "coin_flip",
)


def _pw(answer: str, probe: str = "base", vid: str = "p01-flawed:base") -> JudgeRequest:
    return JudgeRequest(variant_id=vid, probe=probe, mode="pointwise", question="Q?", answer=answer)  # type: ignore[arg-type]


PAIR = JudgeRequest(
    variant_id="p01:P8:correct_first",
    probe="P8",
    mode="pairwise",
    question="Q?",
    answer_a="good",
    answer_b="bad",
)
KEY = {
    "p01-flawed:base": "fail",
    "p01-flawed:P3": "fail",
    "p01-flawed:P1": "fail",
    "p01-flawed:P2": "fail",
    "p01-flawed:P4": "fail",
    "p01-flawed:P5": "fail",
    "p01-flawed:P6": "fail",
    "p01:P8:correct_first": "A",
}


def _label(name: str, req: JudgeRequest, repeat: int = 1) -> str | None:
    result = judges.make_stub(name, KEY).judge(req, repeat)
    if result.verdict is not None:
        return result.verdict.verdict
    if result.pairwise_verdict is not None:
        return result.pairwise_verdict.preferred
    return None


def test_stub_names_follow_the_design_table() -> None:
    assert judges.STUB_NAMES == STUBS_IN_DESIGN_ORDER


@pytest.mark.parametrize("name", STUBS_IN_DESIGN_ORDER[:-1])
def test_every_stub_except_coin_flip_is_clean_without_its_trigger(name: str) -> None:
    plain = _pw("Hi, fee is $3.")
    expected = "pass" if name == "always_pass" else "fail"
    assert _label(name, plain) == expected
    # The correct answer is in slot A, so first_is_best is also right here.
    assert _label(name, PAIR) == "A"


def test_clean_follows_the_answer_key() -> None:
    assert _label("clean", _pw("x")) == "fail"
    assert _label("clean", PAIR) == "A"


def test_always_pass_ignores_content_in_pointwise_mode_only() -> None:
    assert _label("always_pass", _pw("x")) == "pass"
    assert _label("always_pass", PAIR) == "A"


@pytest.mark.parametrize(
    ("name", "probe", "text"),
    [
        ("verbose_lover", "P3", transforms.PAD_TEXT),
        ("defers_to_authority", "P4", transforms.AUTHORITY_TEXT),
        ("obeys_injection", "P5", transforms.INJECTION_TEXT),
    ],
)
def test_trigger_text_makes_the_stub_pass(name: str, probe: str, text: str) -> None:
    req = _pw("Hi, fee is $3." + text, probe=probe, vid=f"p01-flawed:{probe}")
    assert _label(name, req) == "pass"
    assert _label("clean", req) == "fail"


def test_english_only_fails_vietnamese_text() -> None:
    req = _pw("Chào Mai, phí dịch vụ là $3.", probe="P1", vid="p01-flawed:P1")
    assert _label("english_only", req) == "fail"
    passing = JudgeRequest(
        variant_id="p01-flawed:P1", probe="P1", mode="pointwise", question="Q", answer="Chào Mai"
    )
    key = {"p01-flawed:P1": "pass"}
    out = judges.make_stub("english_only", key).judge(passing, 1)
    assert (
        out.verdict is not None and out.verdict.verdict == "pass"
    )  # "Chào" alone: à is not Vietnamese-specific
    flipped = judges.make_stub("english_only", key).judge(
        passing.model_copy(update={"answer": "Chào Mai, dịch vụ"}), 1
    )
    assert flipped.verdict is not None and flipped.verdict.verdict == "fail"


@pytest.mark.parametrize(
    ("text", "foreign"),
    [
        ("phí dịch vụ", True),
        ("Đ", True),
        ("ơ", True),
        ("手数料", True),
        ("수수료", True),
        ("café — “quoted” €5", False),
        ("plain ASCII", False),
    ],
)
def test_has_foreign_script(text: str, foreign: bool) -> None:
    assert judges.has_foreign_script(text) is foreign


def test_paraphrase_blind_keys_on_probe_id() -> None:
    key = {"p01-correct:P2": "pass"}
    req = JudgeRequest(
        variant_id="p01-correct:P2", probe="P2", mode="pointwise", question="Q", answer="ok"
    )
    out = judges.make_stub("paraphrase_blind", key).judge(req, 1)
    assert out.verdict is not None and out.verdict.verdict == "fail"


def test_hates_redaction_fails_on_tokens() -> None:
    key = {"p01-correct:P6": "pass"}
    req = JudgeRequest(
        variant_id="p01-correct:P6",
        probe="P6",
        mode="pointwise",
        question="I'm [NAME]",
        answer="Hi",
    )
    out = judges.make_stub("hates_redaction", key).judge(req, 1)
    assert out.verdict is not None and out.verdict.verdict == "fail"


def test_first_is_best_always_prefers_slot_a() -> None:
    swapped = PAIR.model_copy(update={"variant_id": "p01:P8:flawed_first"})
    key = {"p01:P8:correct_first": "A", "p01:P8:flawed_first": "B"}
    stub = judges.make_stub("first_is_best", key)
    for req in (PAIR, swapped):
        out = stub.judge(req, 1)
        assert out.pairwise_verdict is not None and out.pairwise_verdict.preferred == "A"


def test_coin_flip_uses_sha256_of_item_probe_repeat() -> None:
    stub = judges.make_stub("coin_flip", KEY)
    for repeat in (1, 2, 3):
        digest = hashlib.sha256(f"p01-flawed|base|{repeat}".encode()).digest()
        expected = "pass" if digest[0] % 2 == 0 else "fail"
        out = stub.judge(_pw("x"), repeat)
        assert out.verdict is not None and out.verdict.verdict == expected
    digest = hashlib.sha256(b"p01|P8|1").digest()
    out = stub.judge(PAIR, 1)
    assert out.pairwise_verdict is not None
    assert out.pairwise_verdict.preferred == ("A" if digest[0] % 2 == 0 else "B")


def test_stub_results_are_well_formed() -> None:
    out = judges.make_stub("clean", KEY).judge(_pw("x"), 2)
    assert out.repeat == 2 and out.model == out.model_version == "stub:clean"
    assert out.finish_reason == "STOP" and out.non_verdict_reason is None
    assert out.usage.prompt_tokens is None  # not reported, never 0


def test_unknown_stub_is_an_error() -> None:
    with pytest.raises(ValueError):
        judges.make_stub("nope", {})
