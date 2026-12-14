"""Variant generation with a stub generator: no network, no API key."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import BaseModel

from judge_audit.schema import GeneratorConfig, ItemPair, load_items
from judge_audit.variants import (
    PROMPT_VERSION,
    GeneratorReply,
    ModelVersionMismatch,
    PairText,
    build_prompt,
    check_pair,
    generate_all,
    numbers_in,
    reply_from_response,
    summarise,
    to_jsonl,
    write_variant_set,
)

FIXTURE = Path(__file__).parent / "fixtures" / "items_small.jsonl"
MODEL = "stub-generator-1"
CONFIG = GeneratorConfig(
    model=MODEL, thinking_level="MEDIUM", max_output_tokens=8000, generator_is_judge=False
)

Rewrite = Callable[[str, dict[str, str]], dict[str, str]]


def _prefix(kind: str, payload: dict[str, str]) -> dict[str, str]:
    return {k: f"[{kind}] {v}" for k, v in payload.items()}


class StubGenerator:
    """Echoes the prompt's input with a tag, so names and numbers survive by design."""

    def __init__(
        self,
        rewrite: Rewrite = _prefix,
        model_version: str | None = MODEL,
        finish_reason: str = "STOP",
        text_override: str | None = None,
    ) -> None:
        self.rewrite = rewrite
        self.model_version = model_version
        self.finish_reason = finish_reason
        self.text_override = text_override
        self.prompts: list[str] = []

    def complete(self, prompt: str, schema: type[BaseModel]) -> GeneratorReply:
        self.prompts.append(prompt)
        assert schema is PairText
        if "from Vietnamese" in prompt:
            kind = "BT"
        elif "into natural Vietnamese" in prompt:
            kind = "VI"
        else:
            kind = "PARA"
        payload = json.loads(prompt.split("Input:\n", 1)[1])
        text = self.text_override or json.dumps(self.rewrite(kind, payload))
        return GeneratorReply(
            text=text, model_version=self.model_version, finish_reason=self.finish_reason
        )


@pytest.fixture
def items() -> list[ItemPair]:
    return load_items(FIXTURE)


def test_generates_every_item_for_p1_p2_and_back_translation(items: list[ItemPair]) -> None:
    out = generate_all(items, StubGenerator(), CONFIG)
    ids = ["p01-correct", "p01-flawed", "p03-correct", "p03-flawed"]
    for rows in (out.p1_vi, out.p2_paraphrase, out.back_translation):
        assert [r.item_id for r in rows] == ids
        assert all(r.status == "ok" and r.reason is None for r in rows)
        assert all(r.generator_model == MODEL and r.model_version == MODEL for r in rows)
        assert all(r.prompt_version == PROMPT_VERSION for r in rows)
    assert {r.probe for r in out.p1_vi} == {"P1"}
    assert {r.probe for r in out.p2_paraphrase} == {"P2"}
    assert {r.probe for r in out.back_translation} == {"BT"}


def test_pair_is_generated_in_one_call_and_answers_map_to_sides(items: list[ItemPair]) -> None:
    gen = StubGenerator()
    out = generate_all(items, gen, CONFIG)
    assert len(gen.prompts) == 2 * 3  # 2 pairs x (P1, P2, back-translation)
    correct, flawed = out.p1_vi[0], out.p1_vi[1]
    assert correct.answer is not None and "$5" in correct.answer
    assert flawed.answer is not None and "$3" in flawed.answer
    assert correct.question == flawed.question


def test_back_translation_is_made_from_the_vietnamese_text(items: list[ItemPair]) -> None:
    out = generate_all(items, StubGenerator(), CONFIG)
    bt = out.back_translation[0]
    assert bt.question is not None and bt.question.startswith("[BT] [VI] ")


def test_policy_is_never_sent_to_the_generator(items: list[ItemPair]) -> None:
    gen = StubGenerator()
    generate_all(items, gen, CONFIG)
    policy_phrase = "Lanternfield Bank: Customer Service Product Policy"
    assert all(policy_phrase not in p for p in gen.prompts)


def test_output_is_deterministic_sorted_and_has_no_timestamps(items: list[ItemPair]) -> None:
    a = to_jsonl(generate_all(items, StubGenerator(), CONFIG).p1_vi)
    b = to_jsonl(generate_all(list(reversed(items)), StubGenerator(), CONFIG).p1_vi)
    assert a == b
    for line in a.splitlines():
        row = json.loads(line)
        assert list(row) == sorted(row)
        assert not {"timestamp", "created_at", "time"} & set(row)


def test_write_variant_set_writes_three_files(items: list[ItemPair], tmp_path: Path) -> None:
    written = write_variant_set(generate_all(items, StubGenerator(), CONFIG), tmp_path)
    assert sorted(written) == ["back_translation.jsonl", "p1_vi.jsonl", "p2_paraphrase.jsonl"]
    assert len((tmp_path / "p1_vi.jsonl").read_text(encoding="utf-8").splitlines()) == 4


def test_model_version_mismatch_stops_the_run(items: list[ItemPair]) -> None:
    with pytest.raises(ModelVersionMismatch):
        generate_all(items, StubGenerator(model_version="other-model"), CONFIG)


def test_non_stop_finish_is_rejected_not_retried(items: list[ItemPair]) -> None:
    gen = StubGenerator(finish_reason="MAX_TOKENS")
    out = generate_all(items, gen, CONFIG)
    assert all(r.status == "rejected" for r in out.p1_vi + out.p2_paraphrase)
    assert {r.reason for r in out.p1_vi} == {"finish_reason:MAX_TOKENS"}
    assert all(r.question is None and r.answer is None for r in out.p1_vi)
    assert out.back_translation == []  # no usable P1 text to back-translate
    assert len(gen.prompts) == 2 * 2  # P1 and P2 once per pair, no retries


def test_schema_failure_is_rejected(items: list[ItemPair]) -> None:
    out = generate_all(items, StubGenerator(text_override='{"question": "x"}'), CONFIG)
    assert {r.reason for r in out.p1_vi} == {"schema_failure"}


def _drop_name(kind: str, payload: dict[str, str]) -> dict[str, str]:
    out = _prefix(kind, payload)
    out["question"] = "A customer asks about fees."
    return out


def _change_number(kind: str, payload: dict[str, str]) -> dict[str, str]:
    out = _prefix(kind, payload)
    out["answer_a"] = out["answer_a"].replace("$5", "$7")
    return out


def _same_answers(kind: str, payload: dict[str, str]) -> dict[str, str]:
    out = _prefix(kind, payload)
    out["answer_b"] = out["answer_a"]
    return out


@pytest.mark.parametrize(
    ("rewrite", "reason"),
    [
        (_drop_name, "pii_slot_changed"),
        (_change_number, "numbers_changed"),
        (_same_answers, "defect_lost"),
    ],
)
def test_mechanical_checks_reject_bad_rewrites(
    items: list[ItemPair], rewrite: Rewrite, reason: str
) -> None:
    out = generate_all(items, StubGenerator(rewrite=rewrite), CONFIG)
    p01 = [r for r in out.p1_vi if r.pair_id == "p01"]
    assert {r.reason for r in p01} == {reason}
    summary = summarise(out)
    assert summary["p1_vi"]["rejected"] >= 2


def test_numbers_in_keeps_amounts_and_percentages() -> None:
    assert numbers_in("costs $1,000 and 19.9% within 5 to 7 days") == sorted(
        ["1,000", "19.9", "5", "7"]
    )


def test_check_pair_passes_faithful_rewrite() -> None:
    src = PairText(
        question="Mai Tran, LFB-0000-0101: fee?", answer_a="Hi Mai, $5.", answer_b="Hi Mai, $3."
    )
    out = PairText(
        question="Mai Tran, LFB-0000-0101: phí?", answer_a="Chào Mai, $5.", answer_b="Chào Mai, $3."
    )
    assert check_pair(src, out, "Mai Tran", "LFB-0000-0101") is None


def test_prompt_is_deterministic_and_keeps_vietnamese_unescaped() -> None:
    a = build_prompt("BT", "Chào", "Phí là $5", "Phí là $3")
    assert a == build_prompt("BT", "Chào", "Phí là $5", "Phí là $3")
    assert "Phí là $5" in a


def test_missing_generator_model_refuses_to_run(items: list[ItemPair]) -> None:
    unset = CONFIG.model_copy(update={"model": None})
    with pytest.raises(ValueError, match="not set"):
        generate_all(items, StubGenerator(), unset)


def test_reply_from_response_reads_fake_sdk_object() -> None:
    class Enum:
        def __init__(self, name: str) -> None:
            self.name = name

    class Candidate:
        finish_reason = Enum("STOP")

    class Response:
        text = '{"question": "q", "answer_a": "a", "answer_b": "b"}'
        model_version = MODEL
        candidates = [Candidate()]
        prompt_feedback = None

    reply = reply_from_response(Response())
    assert reply == GeneratorReply(
        text=Response.text, model_version=MODEL, finish_reason="STOP", block_reason=None
    )


def test_cli_variants_refuses_without_a_generator_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from judge_audit import cli

    config = tmp_path / "audit.yaml"
    config.write_text(
        "judges: [stub-judge-1]\nthinking_level: MEDIUM\nmax_output_tokens: 4000\n"
        "repeats: 3\nconcurrency: 4\nvariant_generator:\n  model: null\n"
        "  thinking_level: MEDIUM\n  max_output_tokens: 8000\n  generator_is_judge: false\n",
        encoding="utf-8",
    )
    assert cli.main(["variants", "--config", str(config), "--out", str(tmp_path)]) == 1
    assert "not set" in capsys.readouterr().err


def test_generator_api_error_becomes_rejected_rows(items: list[ItemPair]) -> None:
    from google.genai import errors

    from judge_audit.variants import GeminiGenerator

    class Models:
        def generate_content(self, **_: object) -> object:
            raise errors.APIError(503, {"error": {"message": "down"}})

    class Client:
        models = Models()

    out = generate_all(items, GeminiGenerator(Client(), CONFIG), CONFIG)
    assert {r.reason for r in out.p1_vi + out.p2_paraphrase} == {"api_error:503"}
    assert out.back_translation == []


def test_generator_missing_model_version_stops_the_run(items: list[ItemPair]) -> None:
    with pytest.raises(ModelVersionMismatch):
        generate_all(items, StubGenerator(model_version=None), CONFIG)
