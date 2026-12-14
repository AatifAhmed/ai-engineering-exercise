"""Content-addressed cache and the cached runner: offline, with a counting fake judge."""

import json
import threading
from pathlib import Path

import pytest

from judge_audit import cache, probes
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
from judge_audit.variants import ModelVersionMismatch

FIX = Path(__file__).parent / "fixtures"

REQ = JudgeRequest(variant_id="v1", probe="base", mode="pointwise", question="q", answer="a")


class CountingJudge:
    """Answers from the request; counts calls. Same identity fields as GeminiJudge."""

    model = "fake-model"
    thinking_level = "MEDIUM"

    def __init__(self, fail_on: str | None = None, mismatch_on: str | None = None) -> None:
        self.calls = 0
        self.lock = threading.Lock()
        self.fail_on, self.mismatch_on = fail_on, mismatch_on

    def prompt_version(self, request: JudgeRequest) -> str:
        return f"judge_{request.mode}_v1"

    def judge(self, request: JudgeRequest, repeat: int) -> JudgeResult:
        with self.lock:
            self.calls += 1
        if request.variant_id == self.mismatch_on:
            raise ModelVersionMismatch("served another model")
        common = {
            "variant_id": request.variant_id,
            "probe": request.probe,
            "repeat": repeat,
            "model": self.model,
            "model_version": self.model,
            "thinking_level": "MEDIUM",
            "prompt_version": self.prompt_version(request),
            "finish_reason": "STOP",
            "usage": Usage(prompt_tokens=10, thoughts_tokens=None, output_tokens=2),
        }
        if request.variant_id == self.fail_on:
            return JudgeResult.model_validate({**common, "non_verdict_reason": "schema_failure"})
        if request.mode == "pairwise":
            pv = PairwiseVerdict(preferred="A", rationale="")
            return JudgeResult.model_validate({**common, "pairwise_verdict": pv})
        v = Verdict(verdict="pass", score=5, rationale="")
        return JudgeResult.model_validate({**common, "verdict": v})


@pytest.fixture(scope="module")
def variants() -> list[Variant]:
    pairs = load_items(FIX / "items_small.jsonl")
    v = probes.build_audit_variants(pairs, load_labels(FIX / "labels_small.jsonl"), [])
    return v  # 2 pairs: 4 base, 4 each of P3-P6, 4 P8 = 24 variants


def test_cache_key_depends_on_every_identity_field() -> None:
    k = cache.cache_key("m", "MEDIUM", "pv1", REQ, 1)
    assert len(k) == 64 and k == cache.cache_key("m", "MEDIUM", "pv1", REQ, 1)
    others = [
        cache.cache_key("m2", "MEDIUM", "pv1", REQ, 1),
        cache.cache_key("m", "LOW", "pv1", REQ, 1),
        cache.cache_key("m", "MEDIUM", "pv2", REQ, 1),
        cache.cache_key("m", "MEDIUM", "pv1", REQ.model_copy(update={"answer": "b"}), 1),
        cache.cache_key("m", "MEDIUM", "pv1", REQ, 2),  # repeat index: r2 is not r1
    ]
    assert len({k, *others}) == 6


def test_live_run_calls_once_per_key_and_reports(variants: list[Variant]) -> None:
    judge = CountingJudge(fail_on="p01-correct:P3")
    run = cache.run_cached(judge, variants, repeats=3, cached={}, mode="live", concurrency=4)
    assert judge.calls == 4 * 3 + 20 == len(run.results)
    assert run.new_calls == judge.calls and run.reused == 0
    assert run.summary()["non_verdicts"] == {"schema_failure": 1}
    assert run.summary()["tokens"] == {
        "prompt": 320,
        "thoughts": None,
        "output": 64,
        "calls_with_usage_not_reported": {"prompt": 0, "thoughts": 32, "output": 0},
    }


def test_results_come_back_sorted_and_identical_across_runs(variants: list[Variant]) -> None:
    a = cache.run_cached(CountingJudge(), variants, 3, {}, "live", concurrency=4)
    b = cache.run_cached(CountingJudge(), variants, 3, {}, "live", concurrency=1)
    assert list(a.records) == sorted(a.records)
    assert cache.to_jsonl(a.records) == cache.to_jsonl(b.records)


def test_cached_keys_are_reused_not_re_requested(variants: list[Variant]) -> None:
    first = cache.run_cached(CountingJudge(fail_on="p01-correct:P3"), variants, 3, {}, "live", 4)
    judge = CountingJudge()
    second = cache.run_cached(judge, variants, 3, first.records, "live", 4)
    assert judge.calls == 0 and second.reused == 32
    assert second.records == first.records  # the cached non-verdict stays a non-verdict


def test_replay_never_calls_and_needs_every_key(variants: list[Variant]) -> None:
    full = cache.run_cached(CountingJudge(), variants, 3, {}, "live", 4).records
    judge = CountingJudge()
    replay = cache.run_cached(judge, variants, 3, full, "replay", 4)
    assert judge.calls == 0 and replay.records == full
    partial = dict(list(full.items())[1:])
    with pytest.raises(cache.CacheMiss):
        cache.run_cached(judge, variants, 3, partial, "replay", 4)


def test_model_version_mismatch_aborts_before_anything_is_written(
    variants: list[Variant], tmp_path: Path
) -> None:
    out = tmp_path / "raw.jsonl"
    with pytest.raises(ModelVersionMismatch):
        run = cache.run_cached(
            CountingJudge(mismatch_on="p03-flawed:base"), variants, 3, {}, "live", 4
        )
        cache.write_cache(out, run.records)
    assert not out.exists()


def test_write_and_load_round_trip_without_timestamps(
    variants: list[Variant], tmp_path: Path
) -> None:
    records = cache.run_cached(CountingJudge(), variants, 3, {}, "live", 4).records
    path = tmp_path / "raw" / "fake-model.jsonl"
    cache.write_cache(path, records)
    assert cache.load_cache(path) == records
    lines = path.read_text("utf-8").splitlines()
    assert len(lines) == 32
    row = json.loads(lines[0])
    assert list(row) == ["key", "result"]
    assert "time" not in path.read_text("utf-8")
    assert cache.load_cache(tmp_path / "missing.jsonl") == {}


def test_results_for_probes_round_trip(variants: list[Variant]) -> None:
    run = cache.run_cached(CountingJudge(), variants, 3, {}, "live", 4)
    metrics = probes.compute_metrics(variants, list(run.records.values()), 0.95)
    assert metrics["P0"].n == 4


def test_cli_run_refuses_unpinned_model(capsys: pytest.CaptureFixture[str]) -> None:
    from judge_audit import cli

    args = [
        "run",
        "--judge",
        "gemini-latest",
        "--mode",
        "replay",
        "--data",
        str(FIX / "audit_small"),
    ]
    assert cli.main(args) == 1
    assert "not a pinned judge" in capsys.readouterr().err


def test_cli_replay_with_missing_cache_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from judge_audit import cli

    data = tmp_path / "data"
    data.mkdir()
    for name in ("items.jsonl", "labels.jsonl", "p1_vi.jsonl", "p2_paraphrase.jsonl"):
        (data / name).write_text((FIX / "audit_small" / name).read_text("utf-8"), "utf-8")
    (data / "policy.md").write_text("policy", "utf-8")
    out = tmp_path / "raw"
    args = [
        "run",
        "--judge",
        "gemini-3.8-flash",
        "--mode",
        "replay",
        "--data",
        str(data),
        "--out",
        str(out),
    ]
    assert cli.main(args) == 1
    assert "nothing written" in capsys.readouterr().err
    assert not out.exists()


def test_mismatch_cancels_queued_calls_instead_of_paying_for_them(
    variants: list[Variant],
) -> None:
    first = sorted(v.variant_id for v in variants)[0]
    judge = CountingJudge(mismatch_on=first)
    with pytest.raises(ModelVersionMismatch):
        cache.run_cached(judge, variants, 3, {}, "live", concurrency=1)
    assert judge.calls < 5  # not all 32
