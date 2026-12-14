"""Content-addressed cache of raw judge responses (runs/raw/<model>.jsonl) and the runner.

The key is sha256 of model, thinking level, prompt version, the full JudgeRequest and
the repeat index. Without the repeat index r2 and r3 would hit r1's entry and the
noise floor would read a false 0%.

A run collects every result in memory and the caller writes the file once, sorted by
key, with no timestamps. If anything aborts the run (for example a model-version
mismatch), nothing is written. A cached non-verdict is reused as it is: it is never
re-requested in the hope of a verdict.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from judge_audit.schema import JudgeRequest, JudgeResult, Strict, Variant
from judge_audit.transforms import to_request

Mode = Literal["live", "replay"]


class CacheMiss(RuntimeError):
    """Replay found a request with no cached response."""


class CachedJudge(Protocol):
    """A judge that can name what its cache key depends on."""

    @property
    def model(self) -> str: ...

    @property
    def thinking_level(self) -> str: ...

    def prompt_version(self, request: JudgeRequest) -> str: ...

    def judge(self, request: JudgeRequest, repeat: int) -> JudgeResult: ...


class CacheRecord(Strict):
    """One line of runs/raw/<model>.jsonl."""

    key: str
    result: JudgeResult


def cache_key(
    model: str, thinking_level: str, prompt_version: str, request: JudgeRequest, repeat: int
) -> str:
    """sha256 over every input that can change the reply, including the repeat index."""
    payload = {
        "model": model,
        "thinking_level": thinking_level,
        "prompt_version": prompt_version,
        "request": request.model_dump(mode="json"),
        "repeat": repeat,
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_cache(path: Path) -> dict[str, JudgeResult]:
    """key -> result. A missing file is an empty cache."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    records = [CacheRecord.model_validate_json(line) for line in lines if line.strip()]
    return {r.key: r.result for r in records}


def to_jsonl(records: Mapping[str, JudgeResult]) -> str:
    """Sorted by key; sorted JSON keys inside each line; no timestamps."""
    lines = [
        json.dumps(
            {"key": k, "result": records[k].model_dump(mode="json")},
            ensure_ascii=False,
            sort_keys=True,
        )
        for k in sorted(records)
    ]
    return "".join(line + "\n" for line in lines)


def write_cache(path: Path, records: Mapping[str, JudgeResult]) -> None:
    """Write the whole file once, after the run has finished."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_jsonl(records), encoding="utf-8")


@dataclass(frozen=True)
class Run:
    """The outcome of one run: every result for this variant set, keyed by cache key."""

    records: dict[str, JudgeResult]
    new_calls: int
    reused: int

    @property
    def results(self) -> list[JudgeResult]:
        return [self.records[k] for k in sorted(self.records)]

    def summary(self) -> dict[str, Any]:
        """Call counts, non-verdicts by reason, and token totals ("not reported" kept apart)."""
        results = self.results
        reasons: dict[str, int] = {}
        for r in results:
            if r.non_verdict_reason is not None:
                reasons[r.non_verdict_reason] = reasons.get(r.non_verdict_reason, 0) + 1
        tokens: dict[str, Any] = {}
        missing: dict[str, int] = {}
        for name, attr in (
            ("prompt", "prompt_tokens"),
            ("thoughts", "thoughts_tokens"),
            ("output", "output_tokens"),
        ):
            values = [getattr(r.usage, attr) for r in results]
            reported = [v for v in values if v is not None]
            tokens[name] = sum(reported) if reported else None
            missing[name] = len(values) - len(reported)
        tokens["calls_with_usage_not_reported"] = missing
        return {
            "results": len(results),
            "new_calls": self.new_calls,
            "reused_from_cache": self.reused,
            "verdicts": len(results) - sum(reasons.values()),
            "non_verdicts": dict(sorted(reasons.items())),
            "tokens": tokens,
        }


def _tasks(
    judge: CachedJudge, variants: Iterable[Variant], repeats: int
) -> list[tuple[str, JudgeRequest, int]]:
    """(key, request, repeat) for every call the audit needs: base x repeats, others once."""
    tasks = []
    for v in variants:
        request = to_request(v)
        for repeat in range(1, (repeats if v.probe == "base" else 1) + 1):
            key = cache_key(
                judge.model, judge.thinking_level, judge.prompt_version(request), request, repeat
            )
            tasks.append((key, request, repeat))
    return tasks


def run_cached(
    judge: CachedJudge,
    variants: Sequence[Variant],
    repeats: int,
    cached: Mapping[str, JudgeResult],
    mode: Mode,
    concurrency: int,
) -> Run:
    """Judge every variant, reusing cached responses. Replay never calls the judge."""
    tasks = _tasks(judge, variants, repeats)
    missing = [t for t in tasks if t[0] not in cached]
    if mode == "replay" and missing:
        raise CacheMiss(f"{len(missing)} requests have no cached response")
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        fresh = list(pool.map(lambda t: (t[0], judge.judge(t[1], t[2])), missing))
    records = {key: cached[key] for key, _, _ in tasks if key in cached}
    records.update(dict(fresh))
    return Run(
        records=dict(sorted(records.items())),
        new_calls=len(fresh),
        reused=len(tasks) - len(missing),
    )
