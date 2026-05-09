# news-agent

Summarises the last 24 hours of tech news from Hacker News and any RSS feed you point at it, exposed over the [A2A protocol](https://a2a-protocol.org/) so any A2A-aware client can talk to it.

| | |
|---|---|
| **Status** | Early development. Strands' A2A integration is still marked experimental upstream. |
| **Stack** | Python 3.13, [Strands Agents SDK](https://strandsagents.com/) `1.39+`, `httpx`, `feedparser`, `pydantic`, `structlog` |
| **Models** | Ollama (default, local) or Anthropic Claude |
| **Package manager** | [`uv`](https://docs.astral.sh/uv/) |

## Prerequisites

- Python `>= 3.13`
- `uv >= 0.4` (install: `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- One of:
  - **Ollama** running locally with a tool-capable model (`ollama pull llama3.1`), OR
  - An Anthropic API key (`ANTHROPIC_API_KEY`)

## Quick Start

```bash
git clone <this-repo> && cd strand-agents-a2a
uv sync --all-groups
cp .env.example .env                  # tweak if needed; defaults work for Ollama
cp sources.example.yaml sources.yaml  # optional - omit to default to Hacker News
# point the agent at your sources file
echo 'NEWS_AGENT_SOURCES_FILE=./sources.yaml' >> .env

# Option A: A2A server
uv run news-agent serve               # listens on http://127.0.0.1:9000

# Option B: one-shot CLI digest (no A2A required)
uv run news-agent digest --hours 24

# Option C: ask the running A2A server a question
uv run news-agent ask "Give me a 24h tech news digest"

# Option D: fetch and pretty-print the agent card from the running server
uv run news-agent card
```

The agent card is discoverable at `http://127.0.0.1:9000/.well-known/agent-card.json` and `news-agent card` is just a convenience wrapper around it.

## Architecture

```mermaid
flowchart LR
    Client[A2A Client] -->|JSON-RPC| A2A[A2AServer]
    A2A --> Agent[Strands Agent]
    Agent -->|tool calls| Tools
    Tools --> Pipeline
    Pipeline -->|HN API| HN[(news.ycombinator.com)]
    Pipeline -->|RSS/Atom| RSS[(Configured RSS feeds)]
    Pipeline -->|prompt| Model{Model Factory}
    Model --> Ollama[(Ollama localhost:11434)]
    Model --> Anthropic[(Anthropic API)]
```

Layered, dependencies pointing inward:

| Layer | Module | Responsibility |
|---|---|---|
| Presentation | `__main__.py`, `server.py` | CLI dispatch + A2A server wiring |
| Application | `agent.py`, `tools.py`, `pipeline.py` | Orchestration use cases, Strands tools |
| Domain | `domain.py` | Frozen value objects: `Source`, `Article`, `Digest` |
| Infrastructure | `fetchers.py`, `models.py`, `config.py`, `url_safety.py`, `logging_setup.py` | I/O: HTTP, LLM providers, YAML, SSRF guard, logging |

See [`adrs/`](./adrs) for the architectural decision records.

## Configuration

All process settings come from environment variables or a `.env` file (loaded automatically). All variables are prefixed `NEWS_AGENT_`; full list is in [`.env.example`](./.env.example).

Sources are configured separately in a YAML file (operator-controlled, never user-supplied) referenced by `NEWS_AGENT_SOURCES_FILE`. See [`sources.example.yaml`](./sources.example.yaml). If unset, the agent defaults to a single Hacker News source so it always has something to do.

### Switching model providers

Three ways, in increasing precedence:

1. **Environment variables (recommended for servers):**
   ```bash
   # Ollama (default - local, no API key required)
   NEWS_AGENT_MODEL_PROVIDER=ollama
   NEWS_AGENT_OLLAMA_MODEL_ID=llama3.1

   # Anthropic Claude (default Anthropic model is Haiku 4.5)
   NEWS_AGENT_MODEL_PROVIDER=anthropic
   NEWS_AGENT_ANTHROPIC_API_KEY=sk-ant-...
   NEWS_AGENT_ANTHROPIC_MODEL_ID=claude-haiku-4-5
   ```

2. **Top-level CLI flags (one-off):**
   ```bash
   # Run a one-shot digest with Anthropic Haiku
   uv run news-agent --provider anthropic digest --hours 24

   # Try a different Haiku build, or Sonnet for higher quality
   uv run news-agent --provider anthropic --model claude-sonnet-4-20250514 digest

   # Boot the server with Anthropic instead of Ollama
   uv run news-agent --provider anthropic serve
   ```

3. **Mix:** flags override env vars, which override built-in defaults.

## Useful uv commands

| Command | What it does |
|---|---|
| `uv sync --all-groups` | Install runtime + dev dependencies |
| `uv run news-agent serve` | Start the A2A server |
| `uv run news-agent digest --hours 24` | One-shot digest, prints to stdout |
| `uv run news-agent ask "..."` | Send a prompt to a running A2A server |
| `uv run news-agent card [--url <base>]` | Fetch and pretty-print the agent card |
| `uv run news-agent --provider anthropic digest` | Override the model provider for a single run |
| `uv run news-agent --provider anthropic --model claude-haiku-4-5 serve` | Override provider and model id |
| `uv run pytest` | Run tests with coverage report |
| `uv run ruff check .` | Lint |
| `./scripts/check.sh` | Sync + lint + tests in one shot |

## Security notes

- `Settings.anthropic_api_key` is wrapped in `SecretStr`; a structlog redactor strips obvious secrets from log output.
- Source URLs pass through an SSRF allow-list (`url_safety.py`) that blocks loopback / RFC1918 / link-local / cloud-metadata addresses, even though sources are operator-controlled.
- The summariser system prompt explicitly instructs the LLM to treat fetched article content as untrusted data, mitigating prompt-injection attempts in titles or feed summaries.
- A2A binds to `127.0.0.1` by default; opt in to `0.0.0.0` only after layering authn in front of it.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `configuration error: NEWS_AGENT_ANTHROPIC_API_KEY must be set` | `MODEL_PROVIDER=anthropic` without a key | Export the key or switch to `ollama` |
| `httpx.ConnectError` to `localhost:11434` | Ollama isn't running | `ollama serve` (and `ollama pull llama3.1`) |
| Empty digest | No articles in the time window | Try `--hours 48`, or check `NEWS_AGENT_SOURCES_FILE` |
| `UnsafeUrlError: ... not publicly routable` | A source URL resolves to a private IP | Replace with the public DNS name |

## Project layout

```
.
├── adrs/                    Architectural decision records
├── scripts/                 Shell wrappers for common uv commands
├── src/news_agent/
│   ├── __main__.py         CLI dispatcher (serve | digest | ask)
│   ├── agent.py            Strands Agent assembly
│   ├── config.py           Settings + sources YAML loader
│   ├── domain.py           Frozen value objects
│   ├── fetchers.py         HN + RSS strategies
│   ├── logging_setup.py    JSON logging + secret redaction
│   ├── models.py           Provider factory (Ollama | Anthropic)
│   ├── pipeline.py         FetchAndSummarize use case
│   ├── server.py           A2AServer wiring
│   ├── tools.py            Strands @tool wrappers
│   └── url_safety.py       SSRF allow-list
└── tests/                   Unit + integration tests
```
