# ADR-003: Concurrent synchronous calls now; Batch API as the production path

_Status: accepted. Drafted by the coding agent; edited by the human._

## Context

One audit makes 398 calls per judge. They are independent, so they can run in parallel. The Gemini Batch API is cheaper for large jobs but returns results asynchronously, often minutes to hours later, which fits a nightly control better than an interactive build.

## Decision

- Calls run synchronously with a thread pool of `concurrency` workers (4, from `config/audit.yaml`). Transport errors (429, 5xx) are retried by the SDK's `HttpRetryOptions` (5 attempts) before any reply exists; if retries run out, the call is a non-verdict `api_error:<status>`.
- Results are collected in memory and written once per run, sorted by cache key, so output does not depend on completion order.
- Raw responses are content-addressed, so a later run reuses them and replay needs no API at all.

## Consequences

- Each judge run took roughly 10 to 20 minutes wall clock. If a run is interrupted, nothing is saved, because results are written once at the end. This keeps files deterministic at the cost of resumability.
- **Cache-key boundary:** `cache_key` hashes model, thinking level, prompt version name (`prompt.stem`), full `JudgeRequest` and repeat index. It does not hash `policy.md`, prompt file bytes or `max_output_tokens`. Each dataset therefore uses its own cache folder (for example `runs/raw/v2/`), prompts must be renamed on edit (`_v1`, `_v2`), and changing `max_output_tokens` requires a fresh cache file. Judge cards separately record `dataset_sha256` and `prompt_sha256_*` for lineage.
- Production path, not built: submit the same requests through the Batch API, keyed by the same cache key, and feed the results into the same cache file. Nothing downstream changes, because probes, decisions and cards read only the cache.
