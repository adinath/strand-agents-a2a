#!/usr/bin/env bash
# Pre-flight: lint + tests + coverage. Used locally and in CI.
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --all-groups
uv run ruff check .
uv run pytest
