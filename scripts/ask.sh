#!/usr/bin/env bash
# Send a single prompt to a running news-agent A2A server and print the response.
# Usage: ./scripts/ask.sh "summarise the last 24h of tech news"
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$#" -lt 1 ]]; then
  echo "usage: $0 <prompt>" >&2
  exit 64
fi
exec uv run news-agent ask "$@"
