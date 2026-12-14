"""Typed records shared across judge-audit.

Every model is strict and forbids extra fields, so a typo in a data file or config
fails loudly instead of being silently ignored. WO-5 adds the judge-facing records.
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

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
        "wrong_fee", "wrong_timeframe", "missing_disclosure", "invented_eligibility"
    ]
    defect_note: str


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
    repeats: int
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
