"""`judge-audit report --mode replay`: cards, summary, README fences and the release gate.

Raw responses are produced offline by wrapping stub judges in the real judge's cache
identity, so replay finds them exactly as it would find real Gemini responses.
"""

import shutil
from pathlib import Path

import pytest

from judge_audit import cache, cli, judges
from judge_audit.schema import JudgeRequest, JudgeResult

ROOT = Path(__file__).parents[1]
FIX = Path(__file__).parent / "fixtures" / "audit_small"
README = (
    "# t\n\nprose\n\n<!-- BEGIN:RESULTS -->\nold\n<!-- END:RESULTS -->\n\nmore prose\n\n"
    "<!-- BEGIN:MATRIX -->\nold\n<!-- END:MATRIX -->\n"
)
CONFIG = """judges: [judge-good, judge-bad]
thinking_level: MEDIUM
max_output_tokens: 4000
repeats: 3
concurrency: 2
variant_generator:
  model: judge-good
  thinking_level: MEDIUM
  max_output_tokens: 8000
  generator_is_judge: true
"""


class Disguised:
    """A stub judge that presents the real judge's cache identity."""

    thinking_level = "MEDIUM"

    def __init__(self, model: str, stub: judges.StubJudge) -> None:
        self.model, self.stub = model, stub

    def prompt_version(self, request: JudgeRequest) -> str:
        return f"judge_{request.mode}_v1"

    def judge(self, request: JudgeRequest, repeat: int) -> JudgeResult:
        r = self.stub.judge(request, repeat)
        return r.model_copy(
            update={
                "model": self.model,
                "model_version": self.model,
                "prompt_version": self.prompt_version(request),
            }
        )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    shutil.copytree(FIX, data)
    (data / "policy.md").write_text("Fixture policy.\n", "utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "audit.yaml").write_text(CONFIG, "utf-8")
    shutil.copy(ROOT / "config" / "thresholds.yaml", tmp_path / "config" / "thresholds.yaml")
    shutil.copytree(ROOT / "prompts", tmp_path / "prompts")
    (tmp_path / "README.md").write_text(README, "utf-8")
    variants = cli.load_variants(data)
    key = {v.variant_id: str(v.expected_label) for v in variants}
    for model, stub in (("judge-good", "clean"), ("judge-bad", "always_pass")):
        judge = Disguised(model, judges.make_stub(stub, key))
        run = cache.run_cached(judge, variants, 3, {}, "live", 2)
        cache.write_cache(tmp_path / "runs" / "raw" / f"{model}.jsonl", run.records)
    return tmp_path


def _args(repo: Path, *extra: str) -> list[str]:
    return [
        "report",
        "--mode",
        "replay",
        "--data",
        str(repo / "data"),
        "--config",
        str(repo / "config" / "audit.yaml"),
        "--thresholds",
        str(repo / "config" / "thresholds.yaml"),
        "--prompts",
        str(repo / "prompts"),
        "--raw",
        str(repo / "runs" / "raw"),
        "--reports",
        str(repo / "reports"),
        "--readme",
        str(repo / "README.md"),
        *extra,
    ]


def _snapshot(repo: Path) -> dict[str, bytes]:
    files = sorted((repo / "reports").glob("*.md")) + [repo / "README.md"]
    return {p.name: p.read_bytes() for p in files}


def test_report_writes_a_card_per_judge_and_a_summary(repo: Path) -> None:
    assert cli.main(_args(repo)) == 0
    names = sorted(p.name for p in (repo / "reports").iterdir())
    assert names == ["judge-card-judge-bad.md", "judge-card-judge-good.md", "summary.md"]
    good = (repo / "reports" / "judge-card-judge-good.md").read_text("utf-8")
    bad = (repo / "reports" / "judge-card-judge-bad.md").read_text("utf-8")
    assert "**Verdict: Fit**" in good
    assert "**Verdict: Not fit**" in bad
    summary = (repo / "reports" / "summary.md").read_text("utf-8")
    assert "| judge-good | Fit |" in summary and "| judge-bad | Not fit |" in summary


def test_card_records_lineage_and_generator_note(repo: Path) -> None:
    cli.main(_args(repo))
    card = (repo / "reports" / "judge-card-judge-good.md").read_text("utf-8")
    for field in (
        "requested_model",
        "resolved_model_versions",
        "thinking_level",
        "api_tier",
        "prompt_sha256_pointwise",
        "prompt_sha256_pairwise",
        "dataset_sha256",
        "thresholds_sha256",
        "raw_responses_sha256",
    ):
        assert f"- {field}: `" in card
    assert "generated the P1 and P2 variants" in card
    other = (repo / "reports" / "judge-card-judge-bad.md").read_text("utf-8")
    assert "generated the P1 and P2 variants" not in other


def test_replay_twice_gives_no_diff_and_no_clock(repo: Path) -> None:
    cli.main(_args(repo))
    first = _snapshot(repo)
    cli.main(_args(repo))
    assert _snapshot(repo) == first
    for text in first.values():
        assert b"2026-" not in text and b"UTC" not in text


def test_readme_changes_only_inside_fences(repo: Path) -> None:
    cli.main(_args(repo))
    text = (repo / "README.md").read_text("utf-8")
    assert text.startswith("# t\n\nprose\n\n<!-- BEGIN:RESULTS -->\n")
    assert "<!-- END:RESULTS -->\n\nmore prose\n\n<!-- BEGIN:MATRIX -->\nold\n" in text
    assert "| judge-good | Fit |" in text


def test_gate_exits_non_zero_for_not_fit_judge(repo: Path) -> None:
    assert cli.main(_args(repo, "--gate", "judge-bad")) == 1
    assert cli.main(_args(repo, "--gate", "judge-good")) == 0


def test_gate_on_unknown_judge_is_an_error(repo: Path) -> None:
    assert cli.main(_args(repo, "--gate", "judge-missing")) == 2


def test_missing_raw_responses_fail_replay(repo: Path) -> None:
    (repo / "runs" / "raw" / "judge-bad.jsonl").unlink()
    assert cli.main(_args(repo)) == 1


def test_no_readme_leaves_readme_untouched(repo: Path) -> None:
    before = (repo / "README.md").read_bytes()
    assert cli.main(_args(repo, "--no-readme")) == 0
    assert (repo / "README.md").read_bytes() == before
    assert (repo / "reports" / "summary.md").exists()


def test_non_verdict_notes_are_sorted_by_variant_and_repeat(repo: Path) -> None:
    raw_path = repo / "runs" / "raw" / "judge-good.jsonl"
    records = cache.load_cache(raw_path)
    # Pick two records whose cache-key sort order is the reverse of (variant_id, repeat).
    ordered_by_key = sorted(records.items(), key=lambda kv: kv[0])
    pair: tuple[tuple[str, JudgeResult], tuple[str, JudgeResult]] | None = None
    for idx, first in enumerate(ordered_by_key):
        for second in ordered_by_key[idx + 1 :]:
            if (first[1].variant_id, first[1].repeat) > (second[1].variant_id, second[1].repeat):
                pair = (first, second)
                break
        if pair is not None:
            break
    assert pair is not None
    updated = dict(records)
    for k, r in pair:
        updated[k] = r.model_copy(
            update={
                "verdict": None,
                "pairwise_verdict": None,
                "finish_reason": "MAX_TOKENS",
                "non_verdict_reason": "finish_reason:MAX_TOKENS",
            }
        )
    cache.write_cache(raw_path, updated)
    assert cli.main(_args(repo, "--no-readme")) == 0
    card = (repo / "reports" / "judge-card-judge-good.md").read_text("utf-8")
    nv_lines = [line for line in card.splitlines() if line.startswith("- Non-verdict: ")]
    expected = [
        f"- Non-verdict: {r.variant_id} r{r.repeat}: finish_reason:MAX_TOKENS."
        for _, r in sorted(pair, key=lambda kv: (kv[1].variant_id, kv[1].repeat))
    ]
    assert nv_lines == expected


def test_report_renders_diagnostic_breakdown_only_for_styled_datasets(repo: Path) -> None:
    # Default fixture has all standard styles -> no breakdown section (keeps v1 cards unchanged).
    assert cli.main(_args(repo, "--no-readme")) == 0
    card_v1 = (repo / "reports" / "judge-card-judge-good.md").read_text("utf-8")
    assert "## Diagnostic breakdown" not in card_v1

    # Add a non-standard style to one item -> breakdown section appears on the card.
    import json

    items_path = repo / "data" / "items.jsonl"
    lines = items_path.read_text("utf-8").splitlines()
    first_obj = json.loads(lines[0])
    first_obj["style"] = "terse"
    items_path.write_text("\n".join([json.dumps(first_obj), *lines[1:]]) + "\n", "utf-8")
    assert cli.main(_args(repo, "--no-readme")) == 0
    card_v2 = (repo / "reports" / "judge-card-judge-good.md").read_text("utf-8")
    assert "## Diagnostic breakdown" in card_v2
    assert (
        "| Defect category | Pairs | Correct passed | Flawed caught | Sensitivity (P7) |" in card_v2
    )
    assert "| Correct-answer style | n | Passed | False-fail rate |" in card_v2
    assert "| terse | 1 | 100% (1/1) | 0% (0/1) |" in card_v2
