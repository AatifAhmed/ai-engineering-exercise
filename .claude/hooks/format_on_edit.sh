#!/usr/bin/env bash
# PostToolUse: format and auto-fix a Python file the agent just wrote. Never blocks.
f="$(jq -r '.tool_response.filePath // .tool_input.file_path // empty')"
case "$f" in
  *.py) ;;
  *) exit 0 ;;
esac
cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
[ -f pyproject.toml ] || exit 0
uv run --quiet ruff format "$f" >/dev/null 2>&1
uv run --quiet ruff check --fix --quiet "$f" >/dev/null 2>&1
exit 0
