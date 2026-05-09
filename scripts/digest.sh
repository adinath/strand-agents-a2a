#!/usr/bin/env bash
# Run a one-shot digest without standing up the A2A server.
# Usage: ./scripts/digest.sh [--hours 24]
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run news-agent digest "$@"
