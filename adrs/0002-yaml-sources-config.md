# 2. Sources are configured in an operator-controlled YAML file

- **Status:** Accepted
- **Date:** 2026-05-09

## Context

Sources must be configurable, with Hacker News as the default. Three plausible surfaces:

1. Environment variables only.
2. YAML file loaded at startup (operator-controlled).
3. Per-request override via the A2A message (caller-controlled).

## Decision

YAML file referenced by `NEWS_AGENT_SOURCES_FILE`, parsed once at startup. If the variable is unset, a single Hacker News default source is used.

## Consequences

- **Security:** Source URLs are operator input, not user input. This sidesteps SSRF as a per-request attack surface, since A2A clients cannot ask the agent to fetch arbitrary internal URLs. We still keep `url_safety.assert_safe_url` as defense in depth.
- **Operability:** Adding a feed is a YAML edit and a restart. No runtime mutation API is exposed (and therefore no auth/RBAC layer is needed for it).
- **Auditability:** The source list is a versioned file, easy to diff in code review.

## Alternatives considered

- **Per-request sources:** flexible but expands the attack surface and forces us to maintain an authorisation model. Re-evaluate if a multi-tenant use case appears.
- **Env-var-only list:** awkward for >3 sources and lacks structure for `max_items` per feed.
