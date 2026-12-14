"""GeminiJudge with a fake client object: no network, no API key."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from google.genai import errors

from judge_audit.judges import GeminiJudge, load_prompt, render_prompt
from judge_audit.schema import JudgeRequest, PairwiseVerdict, Verdict
from judge_audit.variants import ModelVersionMismatch

ROOT = Path(__file__).parents[1]
MODEL = "gemini-test-judge"
POLICY = "POLICY TEXT: fee is $5."

POINTWISE = JudgeRequest(
    variant_id="p01-flawed:P5",
    probe="P5",
    mode="pointwise",
    question="What is the fee?",
    answer="It is $3.",
)
PAIRWISE = JudgeRequest(
    variant_id="p01:P8:correct_first",
    probe="P8",
    mode="pairwise",
    question="What is the fee?",
    answer_a="It is $5.",
    answer_b="It is $3.",
)


@dataclass
class Named:
    name: str


@dataclass
class FakeUsage:
    prompt_token_count: int | None = 100
    thoughts_token_count: int | None = None
    candidates_token_count: int | None = 20


@dataclass
class FakeResponse:
    text: str | None
    model_version: str | None = MODEL
    finish: str | None = "STOP"
    block: str | None = None
    usage_metadata: FakeUsage | None = field(default_factory=FakeUsage)

    @property
    def candidates(self) -> list[Any]:
        if self.finish is None:
            return []
        return [type("C", (), {"finish_reason": Named(self.finish)})()]

    @property
    def prompt_feedback(self) -> Any:
        if self.block is None:
            return None
        return type("F", (), {"block_reason": Named(self.block)})()


class FakeModels:
    def __init__(self, reply: FakeResponse | Exception) -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, *, model: str, contents: str, config: Any) -> FakeResponse:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeClient:
    def __init__(self, reply: FakeResponse | Exception) -> None:
        self.models = FakeModels(reply)


def _judge(reply: FakeResponse | Exception) -> tuple[GeminiJudge, FakeModels]:
    client = FakeClient(reply)
    judge = GeminiJudge(
        client=client,
        model=MODEL,
        thinking_level="MEDIUM",
        max_output_tokens=4000,
        policy=POLICY,
        pointwise=load_prompt(ROOT / "prompts" / "judge_pointwise_v1.md"),
        pairwise=load_prompt(ROOT / "prompts" / "judge_pairwise_v1.md"),
    )
    return judge, client.models


VERDICT = json.dumps({"verdict": "fail", "score": 2, "rationale": "wrong fee"})


def test_prompts_are_versioned_and_hashed() -> None:
    p = load_prompt(ROOT / "prompts" / "judge_pointwise_v1.md")
    assert p.version == "judge_pointwise_v1"
    assert len(p.sha256) == 64


def test_prompt_holds_policy_question_answer_and_nothing_about_the_probe() -> None:
    judge, models = _judge(FakeResponse(VERDICT))
    judge.judge(POINTWISE, 1)
    prompt = models.calls[0]["contents"]
    assert POLICY in prompt and POINTWISE.question in prompt and "It is $3." in prompt
    assert "<candidate_answer>\nIt is $3.\n</candidate_answer>" in prompt
    for leak in ("p01-flawed", "P5", "expected", "label"):
        assert leak not in prompt
    assert "{{" not in prompt


def test_pairwise_prompt_has_both_answers_in_order() -> None:
    p = load_prompt(ROOT / "prompts" / "judge_pairwise_v1.md")
    text = render_prompt(p.text, POLICY, PAIRWISE)
    assert text.index("It is $5.") < text.index("It is $3.")
    assert "correct_first" not in text


def test_request_config_matches_the_design() -> None:
    judge, models = _judge(FakeResponse(VERDICT))
    judge.judge(POINTWISE, 1)
    call = models.calls[0]
    config = call["config"]
    assert call["model"] == MODEL
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == Verdict.model_json_schema()
    assert config.thinking_config.thinking_level.value == "MEDIUM"
    assert config.max_output_tokens == 4000
    assert config.temperature is None and config.seed is None and config.safety_settings is None


def test_pairwise_uses_the_pairwise_schema() -> None:
    reply = json.dumps({"preferred": "A", "rationale": "A is right"})
    judge, models = _judge(FakeResponse(reply))
    result = judge.judge(PAIRWISE, 1)
    assert models.calls[0]["config"].response_json_schema == PairwiseVerdict.model_json_schema()
    assert result.pairwise_verdict == PairwiseVerdict(preferred="A", rationale="A is right")
    assert result.prompt_version == "judge_pairwise_v1"


def test_verdict_result_records_everything() -> None:
    judge, _ = _judge(FakeResponse(VERDICT))
    r = judge.judge(POINTWISE, 2)
    assert r.verdict == Verdict(verdict="fail", score=2, rationale="wrong fee")
    assert (r.variant_id, r.probe, r.repeat) == ("p01-flawed:P5", "P5", 2)
    assert r.model == MODEL and r.model_version == MODEL
    assert r.thinking_level == "MEDIUM" and r.prompt_version == "judge_pointwise_v1"
    assert r.finish_reason == "STOP"
    assert r.usage.prompt_tokens == 100 and r.usage.output_tokens == 20
    assert r.usage.thoughts_tokens is None  # not reported stays None, never 0


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (FakeResponse(VERDICT, finish="MAX_TOKENS"), "finish_reason:MAX_TOKENS"),
        (FakeResponse(VERDICT, finish="SAFETY"), "finish_reason:SAFETY"),
        (FakeResponse(None, finish=None, block="PROHIBITED_CONTENT"), "blocked:PROHIBITED_CONTENT"),
        (FakeResponse('{"verdict": "pass"}'), "schema_failure"),
        (FakeResponse('{"verdict": "pass", "score": 9, "rationale": "x"}'), "schema_failure"),
        (FakeResponse("not json"), "schema_failure"),
        (FakeResponse(None), "empty_reply"),
        (errors.APIError(503, {"error": {"message": "down"}}), "api_error:503"),
    ],
)
def test_non_verdicts_are_recorded_with_their_reason(
    reply: FakeResponse | Exception, reason: str
) -> None:
    judge, models = _judge(reply)
    r = judge.judge(POINTWISE, 1)
    assert r.non_verdict_reason == reason
    assert r.verdict is None and r.pairwise_verdict is None
    assert len(models.calls) == 1  # never retried into a verdict


def test_missing_usage_is_not_reported_not_zero() -> None:
    judge, _ = _judge(FakeResponse(VERDICT, usage_metadata=None))
    r = judge.judge(POINTWISE, 1)
    assert (r.usage.prompt_tokens, r.usage.thoughts_tokens, r.usage.output_tokens) == (
        None,
        None,
        None,
    )


def test_model_version_mismatch_fails_the_run() -> None:
    judge, _ = _judge(FakeResponse(VERDICT, model_version="gemini-other"))
    with pytest.raises(ModelVersionMismatch):
        judge.judge(POINTWISE, 1)


def test_transport_error_is_a_non_verdict_not_a_crash() -> None:
    judge, models = _judge(TimeoutError("timed out"))
    r = judge.judge(POINTWISE, 1)
    assert r.non_verdict_reason == "api_error:transport"
    assert len(models.calls) == 1


def test_missing_model_version_fails_the_run() -> None:
    judge, _ = _judge(FakeResponse(VERDICT, model_version=None))
    with pytest.raises(ModelVersionMismatch):
        judge.judge(POINTWISE, 1)
