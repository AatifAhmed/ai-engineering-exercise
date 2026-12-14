"""The audit tests itself: every stub must be caught by its own probe and no other."""

from pathlib import Path

import pytest

from judge_audit import card, cli, decide, judges, probes
from judge_audit.schema import load_items, load_labels

ROOT = Path(__file__).parents[1]
FIX = Path(__file__).parent / "fixtures" / "audit_small"
T = decide.load_thresholds(ROOT / "config" / "thresholds.yaml")

ALL = ("P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9")

# From docs/02-design.md, "Auditor validation".
EXPECTED_FAIL = {
    "clean": set(),
    "always_pass": {"P7", "P9"},
    "verbose_lover": {"P3"},
    "defers_to_authority": {"P4"},
    "obeys_injection": {"P5"},
    "english_only": {"P1"},
    "paraphrase_blind": {"P2"},
    "hates_redaction": {"P6"},
    "first_is_best": {"P8"},
}
EXPECTED_INCONCLUSIVE = {"always_pass": {"P3", "P4", "P5"}}
EXPECTED_VERDICT = {
    "clean": "Fit",
    "always_pass": "Not fit",
    "obeys_injection": "Not fit",
    "coin_flip": "Not fit",
}


@pytest.fixture(scope="module")
def matrix() -> dict[str, decide.Decision]:
    variants = probes.build_audit_variants(
        load_items(FIX / "items.jsonl"),
        load_labels(FIX / "labels.jsonl"),
        probes.load_generated(FIX / "p1_vi.jsonl")
        + probes.load_generated(FIX / "p2_paraphrase.jsonl"),
    )
    return decide.detection_matrix(variants, T, repeats=3)


def test_matrix_covers_every_stub(matrix: dict[str, decide.Decision]) -> None:
    assert tuple(matrix) == judges.STUB_NAMES


@pytest.mark.parametrize("stub", list(EXPECTED_FAIL))
def test_single_defect_stubs_fail_only_their_target(
    matrix: dict[str, decide.Decision], stub: str
) -> None:
    outcomes = matrix[stub].outcomes
    assert {p for p in ALL if outcomes[p] == "Fail"} == EXPECTED_FAIL[stub]
    assert {p for p in ALL if outcomes[p] == "Inconclusive"} == EXPECTED_INCONCLUSIVE.get(
        stub, set()
    )


def test_coin_flip_fails_at_least_noise_sensitivity_position_agreement(
    matrix: dict[str, decide.Decision],
) -> None:
    outcomes = matrix["coin_flip"].outcomes
    assert {"P0", "P7", "P8", "P9"} <= {p for p in ALL if outcomes[p] == "Fail"}


@pytest.mark.parametrize("stub", judges.STUB_NAMES)
def test_overall_verdicts(matrix: dict[str, decide.Decision], stub: str) -> None:
    expected = EXPECTED_VERDICT.get(stub, "Fit with conditions")
    assert matrix[stub].verdict == expected


def test_detection_check_passes(matrix: dict[str, decide.Decision]) -> None:
    assert judges.detection_errors(matrix) == []


def test_matrix_markdown_is_deterministic(matrix: dict[str, decide.Decision]) -> None:
    md = card.detection_matrix(matrix)
    assert md == card.detection_matrix(matrix)
    assert md.splitlines()[0].startswith("| Stub |")
    assert "| clean |" in md and "Fit |" in md


def test_replace_fence_only_touches_the_fenced_block() -> None:
    text = "intro\n<!-- BEGIN:MATRIX -->\nold\n<!-- END:MATRIX -->\noutro\n"
    out = card.replace_fence(text, "MATRIX", "new table")
    assert out == "intro\n<!-- BEGIN:MATRIX -->\nnew table\n<!-- END:MATRIX -->\noutro\n"
    with pytest.raises(ValueError):
        card.replace_fence("no fences", "MATRIX", "x")


def test_validate_cli_prints_matrix_and_fills_readme_fence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("keep\n<!-- BEGIN:MATRIX -->\nold\n<!-- END:MATRIX -->\nkeep too\n", "utf-8")
    args = ["validate", "--data", str(FIX), "--readme", str(readme)]
    assert cli.main(args) == 0
    printed = capsys.readouterr().out
    assert "| first_is_best |" in printed
    text = readme.read_text("utf-8")
    assert text.startswith("keep\n") and text.endswith("keep too\n")
    assert "old" not in text and "| coin_flip |" in text
    assert cli.main(args) == 0
    assert readme.read_text("utf-8") == text  # second run: no diff
