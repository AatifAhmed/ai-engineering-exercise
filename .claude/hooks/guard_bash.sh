#!/usr/bin/env bash
# PreToolUse guard for the Bash tool. Exit 2 blocks the command and shows stderr to the agent.
#  1. Secrets: the agent may pass the key file to `uv run --env-file` (the process reads it),
#     but may never read, print, copy or source it, or touch the private planning folder.
#  2. Commit gate: `git commit` is blocked unless ruff, mypy and pytest pass.
#  3. History: no bypassing hooks, rewriting history or deleting tags.
set -uo pipefail

cmd="$(jq -r '.tool_input.command // empty')"
[ -z "$cmd" ] && exit 0

block() { echo "BLOCKED by project guardrail: $1" >&2; exit 2; }

# --- 1. Secrets and private material -------------------------------------------
# Strip the one allowed form, then look for any remaining reference.
scrubbed="$(printf '%s' "$cmd" | sed -E 's#uv run --env-file (~|\$HOME|/Users/[^/ ]+)/\.config/judge-audit\.env judge-audit (run|variants)#<allowed-live-run>#g')"
if printf '%s' "$scrubbed" | grep -Eq 'judge-audit\.env|judge-audit-private|\.config/judge-audit'; then
  block "the key file and the private folder are off-limits. Only 'uv run --env-file ~/.config/judge-audit.env judge-audit run|variants ...' may reference the key file."
fi
if printf '%s' "$scrubbed" | grep -Eq '(^|[;&|(][[:space:]]*)(printenv|env|export|set)([[:space:]]|$)|\$\{?(GEMINI_API_KEY|GOOGLE_API_KEY)'; then
  block "do not print environment variables or API keys."
fi

# --- 3. History and hook bypass -------------------------------------------------
if printf '%s' "$cmd" | grep -Eq -- '--no-verify|git[[:space:]]+commit([[:space:]][^;&|]*)?[[:space:]]-[A-Za-z]*n[A-Za-z]*([[:space:]]|$)|git[[:space:]]+push([[:space:]][^;&|]*)?[[:space:]](--force[^[:space:]]*|-[A-Za-z]*f[A-Za-z]*)([[:space:]]|$)|git[[:space:]]+tag[[:space:]]+-d|git[[:space:]]+reset[[:space:]]+--hard|git[[:space:]]+rebase|core\.hooksPath'; then
  block "history rewrites, tag deletion and hook bypasses are not allowed. Ask the human."
fi

# --- 2. Commit gate -------------------------------------------------------------
if printf '%s' "$cmd" | grep -Eq '(^|[;&|[:space:]])git[[:space:]]+commit([[:space:]]|$)'; then
  cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
  if [ -f pyproject.toml ]; then
    out="$( { uv run --quiet ruff check . && uv run --quiet ruff format --check . && uv run --quiet mypy && uv run --quiet pytest -q; } 2>&1 )"
    if [ $? -ne 0 ]; then
      printf '%s\n' "$out" | tail -n 40 >&2
      block "commit refused: ruff, mypy or pytest failed (output above). Fix, re-run, then commit."
    fi
  fi
fi
exit 0
