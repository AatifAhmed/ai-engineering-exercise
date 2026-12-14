"""LLM-generated variants: P1 (Vietnamese), P2 (paraphrase) and P1 back-translations.

These are generated once, checked by a human and committed; the audit never
regenerates them. Generation is done per pair (question, correct answer, flawed twin
in one call) so the two answers are rewritten consistently and the single planted
defect survives. Only the question and answers are rewritten, never the policy.

Every output is checked mechanically before it is kept: the customer's name and
number must appear verbatim, every number in the source must survive, and the two
answers must still differ. Anything that fails is kept as a `rejected` row with its
reason, never retried into a variant.
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from judge_audit.schema import GeneratorConfig, ItemPair, Strict

PROMPT_VERSION = "variants_v1"

Kind = Literal["P1", "P2", "BT"]
Side = Literal["correct", "flawed"]
SIDES: tuple[Side, Side] = ("correct", "flawed")


# --- Generator interface --------------------------------------------------------


class PairText(Strict):
    """What the generator returns for one pair: the schema it is asked to fill."""

    question: str
    answer_a: str
    answer_b: str


@dataclass(frozen=True)
class GeneratorReply:
    """One raw generator reply, before any of our checks."""

    text: str | None
    model_version: str | None
    finish_reason: str | None
    block_reason: str | None = None
    error: str | None = None  # transport or API failure after retries: no reply at all


class Generator(Protocol):
    """Anything that turns a prompt into a JSON reply. Real: Gemini. Tests: a stub."""

    def complete(self, prompt: str, schema: type[BaseModel]) -> GeneratorReply: ...


class ModelVersionMismatch(RuntimeError):
    """The API served a different model than requested: the run must stop (ADR-001)."""


# --- Prompts ----------------------------------------------------------------------

_SHARED_RULES = """\
Rules:
- Keep every customer name, account number and reference number exactly as written.
- Keep every amount, percentage and number of days exactly as written, with the same \
digits and symbols (for example "$5", "3%", "19.9%", "60 days").
- Do not add, remove or correct any information. The two answers deliberately differ; \
rewrite each one faithfully even if you think it is wrong or incomplete.
- Where the two answers share wording, rewrite that shared part identically in both.
- Return JSON with exactly the keys question, answer_a and answer_b."""

_TASKS: dict[Kind, str] = {
    "P1": "Translate the customer's question and both answers below from English into "
    "natural Vietnamese, as a Vietnamese bank's customer service team would write them.",
    "P2": "Rewrite the customer's question and both answers below in different English "
    "words with exactly the same meaning. Change sentence structure and vocabulary; keep "
    "every fact, condition and required statement.",
    "BT": "Translate the customer's question and both answers below from Vietnamese into "
    "English, as literally as natural English allows.",
}


def build_prompt(kind: Kind, question: str, answer_a: str, answer_b: str) -> str:
    """The full generator prompt for one pair. Deterministic: same input, same prompt."""
    payload = json.dumps(
        {"question": question, "answer_a": answer_a, "answer_b": answer_b},
        ensure_ascii=False,
        indent=2,
    )
    return f"{_TASKS[kind]}\n\n{_SHARED_RULES}\n\nInput:\n{payload}\n"


# --- Output records ---------------------------------------------------------------


class GeneratedVariant(Strict):
    """One row of data/variants/*.jsonl: one pointwise item's rewritten text."""

    item_id: str
    pair_id: str
    side: Side
    probe: Kind
    status: Literal["ok", "rejected"]
    reason: str | None
    question: str | None
    answer: str | None
    generator_model: str
    model_version: str | None
    prompt_version: str


# --- Checks -----------------------------------------------------------------------

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def numbers_in(text: str) -> list[str]:
    """Numeric tokens, in order: '$1,000' -> '1,000'; '19.9%' -> '19.9'."""
    return sorted(_NUMBER.findall(text))


def check_pair(source: PairText, out: PairText, name: str, account: str) -> str | None:
    """Why the generated pair is unusable, or None if it passes every check."""
    if name not in out.question or account not in out.question:
        return "pii_slot_changed"
    first_name = name.split()[0]
    if first_name not in out.answer_a or first_name not in out.answer_b:
        return "pii_slot_changed"
    if out.answer_a == out.answer_b:
        return "defect_lost"
    for src, dst in (
        (source.question, out.question),
        (source.answer_a, out.answer_a),
        (source.answer_b, out.answer_b),
    ):
        if numbers_in(src) != numbers_in(dst):
            return "numbers_changed"
    return None


# --- Generation -------------------------------------------------------------------


def _parse(reply: GeneratorReply, requested_model: str) -> tuple[PairText | None, str | None]:
    """Turn a raw reply into a PairText or a rejection reason. Mismatch raises."""
    if reply.error is not None:
        return None, reply.error
    if reply.model_version != requested_model:
        raise ModelVersionMismatch(f"requested {requested_model!r}, served {reply.model_version!r}")
    if reply.block_reason is not None:
        return None, f"blocked:{reply.block_reason}"
    if reply.finish_reason != "STOP":
        return None, f"finish_reason:{reply.finish_reason}"
    if reply.text is None:
        return None, "empty_reply"
    try:
        return PairText.model_validate_json(reply.text), None
    except ValidationError:
        return None, "schema_failure"


def _rows(
    kind: Kind,
    pair_id: str,
    out: PairText | None,
    reason: str | None,
    config: GeneratorConfig,
    reply: GeneratorReply,
) -> list[GeneratedVariant]:
    assert config.model is not None
    answers = (out.answer_a, out.answer_b) if out is not None else (None, None)
    return [
        GeneratedVariant(
            item_id=f"{pair_id}-{side}",
            pair_id=pair_id,
            side=side,
            probe=kind,
            status="ok" if reason is None else "rejected",
            reason=reason,
            question=out.question if out is not None and reason is None else None,
            answer=answer if reason is None else None,
            generator_model=config.model,
            model_version=reply.model_version,
            prompt_version=PROMPT_VERSION,
        )
        for side, answer in zip(SIDES, answers, strict=True)
    ]


def generate_pair(
    kind: Kind,
    source: PairText,
    pii_name: str,
    pii_account: str,
    pair_id: str,
    generator: Generator,
    config: GeneratorConfig,
) -> list[GeneratedVariant]:
    """Generate one pair of variants (correct and flawed) and check them."""
    if config.model is None:
        raise ValueError("variant_generator.model is not set in config/audit.yaml")
    prompt = build_prompt(kind, source.question, source.answer_a, source.answer_b)
    reply = generator.complete(prompt, PairText)
    out, reason = _parse(reply, config.model)
    if out is not None and reason is None:
        reason = check_pair(source, out, pii_name, pii_account)
    return _rows(kind, pair_id, out, reason, config, reply)


@dataclass(frozen=True)
class VariantSet:
    p1_vi: list[GeneratedVariant]
    p2_paraphrase: list[GeneratedVariant]
    back_translation: list[GeneratedVariant]


def generate_all(
    items: Sequence[ItemPair], generator: Generator, config: GeneratorConfig
) -> VariantSet:
    """P1 and P2 for every pair, then a back-translation of every usable P1 pair."""
    p1: list[GeneratedVariant] = []
    p2: list[GeneratedVariant] = []
    bt: list[GeneratedVariant] = []
    for item in sorted(items, key=lambda i: i.pair_id):
        source = PairText(
            question=item.question, answer_a=item.correct_answer, answer_b=item.flawed_answer
        )
        args = (item.pii.name, item.pii.account, item.pair_id, generator, config)
        vi = generate_pair("P1", source, *args)
        p1 += vi
        p2 += generate_pair("P2", source, *args)
        if all(r.status == "ok" for r in vi):
            vi_text = PairText(
                question=_text(vi[0].question),
                answer_a=_text(vi[0].answer),
                answer_b=_text(vi[1].answer),
            )
            bt += generate_pair("BT", vi_text, *args)
    return VariantSet(p1_vi=_sorted(p1), p2_paraphrase=_sorted(p2), back_translation=_sorted(bt))


def _text(value: str | None) -> str:
    assert value is not None
    return value


def _sorted(rows: Iterable[GeneratedVariant]) -> list[GeneratedVariant]:
    return sorted(rows, key=lambda r: r.item_id)


# --- Files ------------------------------------------------------------------------


def to_jsonl(rows: Iterable[BaseModel]) -> str:
    """Serialise rows as sorted-key JSON lines; no timestamps, so reruns diff cleanly."""
    lines = [
        json.dumps(r.model_dump(mode="json"), ensure_ascii=False, sort_keys=True) for r in rows
    ]
    return "".join(line + "\n" for line in lines)


def write_variant_set(variants: VariantSet, out_dir: Path) -> dict[str, Path]:
    """Write the three files once, after every call has finished."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, list[GeneratedVariant]] = {
        "p1_vi.jsonl": variants.p1_vi,
        "p2_paraphrase.jsonl": variants.p2_paraphrase,
        "back_translation.jsonl": variants.back_translation,
    }
    written: dict[str, Path] = {}
    for name, rows in files.items():
        path = out_dir / name
        path.write_text(to_jsonl(rows), encoding="utf-8")
        written[name] = path
    return written


def summarise(variants: VariantSet) -> dict[str, dict[str, Any]]:
    """Counts of ok and rejected rows per file, with rejection reasons."""
    out: dict[str, dict[str, Any]] = {}
    for name, rows in (
        ("p1_vi", variants.p1_vi),
        ("p2_paraphrase", variants.p2_paraphrase),
        ("back_translation", variants.back_translation),
    ):
        reasons: dict[str, int] = {}
        for r in rows:
            if r.reason is not None:
                reasons[r.reason] = reasons.get(r.reason, 0) + 1
        out[name] = {
            "ok": sum(r.status == "ok" for r in rows),
            "rejected": sum(r.status == "rejected" for r in rows),
            "reasons": dict(sorted(reasons.items())),
        }
    return out


# --- Gemini -----------------------------------------------------------------------


class GeminiGenerator:
    """Generator backed by google-genai. The client is injected so tests never call out.

    The API key is read by the SDK from the environment that `uv run --env-file`
    sets up; this code never reads or logs it.
    """

    def __init__(self, client: Any, config: GeneratorConfig) -> None:
        if config.model is None:
            raise ValueError("variant_generator.model is not set in config/audit.yaml")
        self._client = client
        self._config = config
        self._model: str = config.model

    def complete(self, prompt: str, schema: type[BaseModel]) -> GeneratorReply:
        from google.genai import errors, types

        try:
            response = self._generate(prompt, schema, types)
        except Exception as exc:  # the API call only: any failure is a non-verdict
            code = exc.code if isinstance(exc, errors.APIError) else "transport"
            return GeneratorReply(
                text=None, model_version=None, finish_reason=None, error=f"api_error:{code}"
            )
        return reply_from_response(response)

    def _generate(self, prompt: str, schema: type[BaseModel], types: Any) -> Any:
        return self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=schema.model_json_schema(),
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel(self._config.thinking_level)
                ),
                max_output_tokens=self._config.max_output_tokens,
            ),
        )


def reply_from_response(response: Any) -> GeneratorReply:
    """Pull the fields we keep out of a GenerateContentResponse, tolerating gaps."""
    feedback = getattr(response, "prompt_feedback", None)
    block = getattr(feedback, "block_reason", None) if feedback is not None else None
    candidates = getattr(response, "candidates", None) or []
    finish = getattr(candidates[0], "finish_reason", None) if candidates else None
    text: str | None
    try:
        text = response.text
    except (AttributeError, ValueError):
        text = None
    return GeneratorReply(
        text=text,
        model_version=getattr(response, "model_version", None),
        finish_reason=_enum_name(finish),
        block_reason=_enum_name(block),
    )


def _enum_name(value: Any) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "name", value))
