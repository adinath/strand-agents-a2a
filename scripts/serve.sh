#!/usr/bin/env bash
# Start the news-agent A2A server using whatever provider is configured in .env.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run news-agent serve "$@"
