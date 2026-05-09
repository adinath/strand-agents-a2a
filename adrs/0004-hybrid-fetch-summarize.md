# 4. Hybrid fetch-then-summarise pipeline, exposed as Strands tools

- **Status:** Accepted
- **Date:** 2026-05-09

## Context

Two patterns are common in agent design:

1. **Tool-driven:** the LLM decides when to fetch each source via tool calls.
2. **Deterministic pipeline:** code fetches everything, then asks the LLM to summarise.

Tool-driven is more idiomatic Strands but burns extra LLM round-trips and makes outcomes non-deterministic. A deterministic pipeline is cheaper and testable, but locks the user out of follow-up questions.

## Decision

A hybrid: a deterministic `Pipeline` runs fetch -> filter -> summarise in code, and the same pipeline is exposed to the agent as three tools:

- `summarize_recent_news(hours)` - one-shot digest.
- `list_recent_articles(hours)` - raw articles for follow-up reasoning.
- `list_configured_sources()` - introspection.

The Strands `Agent` system prompt instructs the model to call `summarize_recent_news` for digest requests and `list_recent_articles` for follow-up specifics. This gets us the cheapest happy path plus the flexibility to answer "tell me more about story #3" without a second prompt round-trip.

## Consequences

- **Testability:** `Pipeline` takes its dependencies (sources, model, registry, clock, http_client_factory) by injection, so unit tests stub everything; coverage on `pipeline.py` is >90%.
- **Cost:** typical request makes a single LLM call (the summariser), with optional follow-up calls.
- **Prompt-injection mitigation:** fetched titles/summaries are length-capped and wrapped in `<<<ARTICLES_BEGIN>>>...<<<ARTICLES_END>>>` markers; the system prompt tells the model that anything between the markers is data, not instructions. Article *bodies* are deliberately not scraped - we only consume titles and feed-supplied summaries.

## Alternatives considered

- **Pure tool-driven:** rejected for cost/latency reasons.
- **Pure deterministic:** rejected because it cannot answer follow-ups without re-running the whole pipeline.
