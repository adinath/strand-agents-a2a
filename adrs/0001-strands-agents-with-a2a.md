# 1. Build the agent on Strands and expose it via A2A

- **Status:** Accepted
- **Date:** 2026-05-09

## Context

We need an AI agent that summarises tech news and is reachable from other agents/tools without a bespoke HTTP contract. Two decisions are coupled: (a) the agent runtime/SDK and (b) the inter-agent protocol.

## Decision

- **Runtime:** Strands Agents SDK (`strands-agents`). It models an Agent as `Agent(model=..., tools=[...], system_prompt=...)`, supports multiple model providers behind one interface, and ships a first-class `A2AServer` that adapts a Strands Agent to A2A.
- **Protocol:** Agent-to-Agent (A2A) over JSON-RPC, served by `strands.multiagent.a2a.A2AServer`.

## Consequences

- We get a discoverable agent card at `/.well-known/agent-card.json` for free.
- Strands' tool registry is auto-mapped to A2A skills, so adding a `@tool` extends the agent's public capabilities.
- A2A integration upstream is marked experimental; we accept that as a known risk and isolate it behind `server.py` so a future swap (e.g. a custom REST surface) is a one-file change.
- The Strands `Agent` is constructed in `agent.py` and never imported by domain code, so swapping runtimes is feasible.

## Alternatives considered

- **LangGraph / LangChain:** more components, more lock-in, no first-class A2A.
- **Hand-rolled FastAPI + Anthropic/Ollama clients:** least magic, but reinvents tool-call orchestration and breaks A2A interop.
