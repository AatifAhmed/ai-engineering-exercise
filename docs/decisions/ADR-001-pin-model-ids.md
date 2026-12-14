# ADR-001: Pin model IDs and detect silent model swaps

_Status: accepted. Drafted by the coding agent; edited by the human._

## Context

A judge card is evidence about one model. If the model behind an ID changes (an alias such as `-latest` moving, or a provider swapping the serving model), the card describes a model that is no longer running, and nobody notices. The audit also generates variants with a model, so the same risk applies to the data.

## Decision

- `config/audit.yaml` lists exact model IDs only. `schema.AuditConfig` rejects aliases (`latest` in any form) at load time.
- Every response's `model_version` is recorded in `runs/raw/<model>.jsonl`. If the API reports a different model than requested, the run raises `ModelVersionMismatch` and writes nothing (`judges.GeminiJudge`, `variants.generate_pair`).
- The cache key includes the model ID, thinking level and prompt version, so a change to any of them is a cache miss, not a silent reuse.
- Each card prints the requested model and every resolved `model_version` seen.

## Consequences

- A provider-side version bump fails the run loudly; a human decides whether to re-audit.
- If `model_version` is absent from a response, it is stored as not reported and does not fail the run; this is a gap, listed in the limitations.
- All committed runs (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-4-carbon`, and the variant generator) resolved to exactly the requested ID.
