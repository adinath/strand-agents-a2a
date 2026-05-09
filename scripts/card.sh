#!/usr/bin/env bash
# Fetch and pretty-print the agent card from a running news-agent A2A server.
# Usage: ./scripts/card.sh [--url http://host:port]
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run news-agent card "$@"
