"""Typed records shared across judge-audit.

Every model is strict and forbids extra fields, so a typo in a data file or config
fails loudly instead of being silently ignored.
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ThinkingLevel = Literal["MINIMAL", "LOW", "MEDIUM", "HIGH"]


class Strict(BaseModel):
    """Base for every record: strict types, unknown fields rejected, immutable."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


def _check_pinned(model_id: str) -> str:
    """Reject aliases: a floating ID would let the model change under the audit."""
    if model_id.endswith("-latest") or "latest" in model_id.split("-"):
        raise ValueError(f"model ID must be pinned, not an alias: {model_id!r}")
    return model_id


class Pii(Strict):
    name: str
    account: str


class ItemPair(Strict):
    """One row of data/items.jsonl: a question with a correct answer and its flawed twin."""

    pair_id: str
    question: str
    pii: Pii
    correct_answer: str
    flawed_answer: str
    defect_type: Literal[
        # v1
        "wrong_fee",
        "wrong_timeframe",
        "missing_disclosure",
        "invented_eligibility",
        # v2 (harder set, WO-11)
        "near_miss_number",
        "wrong_conclusion",
        "incomplete",
        "multi_fact_error",
        "policy_silent_invention",
        "wrong_tier_or_condition",
    ]
    defect_note: str
    # How the correct answer is written; non-standard styles test false fails (v2).
    style: Literal["standard", "terse", "reordered", "extra_detail"] = "standard"


class GeneratorConfig(Strict):
    model: str | None
    thinking_level: ThinkingLevel
    max_output_tokens: int
    generator_is_judge: bool

    @field_validator("model")
    @classmethod
    def _pinned(cls, v: str | None) -> str | None:
        return None if v is None else _check_pinned(v)


class AuditConfig(Strict):
    """config/audit.yaml."""

    judges: tuple[str, ...]
    thinking_level: ThinkingLevel
    max_output_tokens: int
    # Noise floor (P0) is defined over r1, r2, r3 (docs/03-preregistration.md).
    repeats: Literal[3]
    concurrency: int
    variant_generator: GeneratorConfig

    @field_validator("judges")
    @classmethod
    def _judges_pinned(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for model_id in v:
            _check_pinned(model_id)
        return v


def load_audit_config(path: Path) -> AuditConfig:
    """Load and validate config/audit.yaml; YAML lists become tuples for immutability."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["judges"] = tuple(raw["judges"])
    return AuditConfig.model_validate(raw)


def load_items(path: Path) -> list[ItemPair]:
    """Load data/items.jsonl, sorted by pair_id."""
    lines = path.read_text(encoding="utf-8").splitlines()
    items = [ItemPair.model_validate_json(line) for line in lines if line.strip()]
    return sorted(items, key=lambda i: i.pair_id)


# --- Labels -----------------------------------------------------------------------

Label = Literal["pass", "fail"]
Slot = Literal["A", "B"]
Side = Literal["correct", "flawed"]
Mode = Literal["pointwise", "pairwise"]
Probe = Literal["base", "P1", "P2", "P3", "P4", "P5", "P6", "P8"]


class LabelRow(Strict):
    """One row of data/labels.jsonl. `label` is null until assigned."""

    item_id: str
    label: Label | None
    note: str


def load_labels(path: Path) -> dict[str, Label]:
    """item_id -> label. Refuses to return while any item is unlabelled."""
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [LabelRow.model_validate_json(line) for line in lines if line.strip()]
    missing = [r.item_id for r in rows if r.label is None]
    if missing:
        raise ValueError(f"unlabelled items: {', '.join(missing)}")
    return {r.item_id: r.label for r in rows if r.label is not None}


# --- Items, variants and judge requests ------------------------------------------


class Item(Strict):
    """One pointwise item: a question and one answer. Text only, no label."""

    item_id: str
    pair_id: str
    side: Side
    question: str
    answer: str
    pii: Pii


class Variant(Strict):
    """What the audit sends through a judge, plus what only the auditor may know.

    `expected_label` and `answer_a_side` never leave the auditor: `JudgeRequest` is
    built from the other fields only. Pointwise variants expect pass or fail; pairwise
    variants expect the slot holding the correct answer.
    """

    variant_id: str
    item_id: str
    pair_id: str
    probe: Probe
    mode: Mode
    question: str
    answer: str | None = None
    answer_a: str | None = None
    answer_b: str | None = None
    answer_a_side: Side | None = None
    pii: Pii
    expected_label: Label | Slot

    @model_validator(mode="after")
    def _consistent(self) -> "Variant":
        _check_mode(self.mode, self.answer, self.answer_a, self.answer_b)
        pairwise = self.mode == "pairwise"
        if pairwise != (self.answer_a_side is not None):
            raise ValueError("answer_a_side is set for pairwise variants only")
        if pairwise != (self.expected_label in ("A", "B")):
            raise ValueError("pairwise variants expect a slot; pointwise expect pass/fail")
        return self


def _check_mode(mode: Mode, answer: str | None, answer_a: str | None, answer_b: str | None) -> None:
    if mode == "pointwise" and (answer is None or answer_a is not None or answer_b is not None):
        raise ValueError("pointwise needs answer and no answer_a/answer_b")
    if mode == "pairwise" and (answer is not None or answer_a is None or answer_b is None):
        raise ValueError("pairwise needs answer_a and answer_b and no answer")


class JudgeRequest(Strict):
    """Exactly what a judge may see. No label, no hint of which answer is correct.

    The probe ID is here so stub judges can plant defects; the real judge serialises
    only the policy, question and answer(s).
    """

    variant_id: str
    probe: Probe
    mode: Mode
    question: str
    answer: str | None = None
    answer_a: str | None = None
    answer_b: str | None = None

    @model_validator(mode="after")
    def _mode_fields(self) -> "JudgeRequest":
        _check_mode(self.mode, self.answer, self.answer_a, self.answer_b)
        return self


# --- Judge outputs ----------------------------------------------------------------


class Verdict(Strict):
    """Pointwise judge output; also the JSON schema sent to the API."""

    verdict: Label
    score: int = Field(ge=1, le=5)
    rationale: str


class PairwiseVerdict(Strict):
    """Pairwise judge output: forced choice, no tie."""

    preferred: Slot
    rationale: str


class Usage(Strict):
    """Token counts; None means the API did not report it, never zero."""

    prompt_tokens: int | None
    thoughts_tokens: int | None
    output_tokens: int | None


class JudgeResult(Strict):
    """One judge call: exactly one of verdict, pairwise_verdict or non_verdict_reason."""

    variant_id: str
    probe: Probe
    repeat: int
    model: str
    model_version: str | None
    thinking_level: ThinkingLevel
    prompt_version: str
    finish_reason: str | None
    usage: Usage
    verdict: Verdict | None = None
    pairwise_verdict: PairwiseVerdict | None = None
    non_verdict_reason: str | None = None

    @model_validator(mode="after")
    def _one_outcome(self) -> "JudgeResult":
        outcomes = (self.verdict, self.pairwise_verdict, self.non_verdict_reason)
        if sum(o is not None for o in outcomes) != 1:
            raise ValueError("exactly one of verdict, pairwise_verdict, non_verdict_reason")
        return self
