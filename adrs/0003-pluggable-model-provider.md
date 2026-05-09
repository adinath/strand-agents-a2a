# 3. Model provider selection via Factory, with Ollama as default

- **Status:** Accepted
- **Date:** 2026-05-09

## Context

The agent must work with both a local Ollama model and Anthropic Claude. Switching providers should not require code changes, and the default must work out of the box.

## Decision

`models.build_model(settings)` is a Factory keyed on `Settings.model_provider`. Builders for Ollama and Anthropic live in a private `_BUILDERS` registry. The default provider is Ollama because:

1. No API key is needed for first-run.
2. It works fully offline once the model is pulled.
3. It is the safest default for evaluation use-cases.

`anthropic_api_key` is stored as `pydantic.SecretStr` so it cannot be accidentally serialised or logged.

When the Anthropic provider is selected, the default `anthropic_model_id` is `claude-haiku-4-5`. Haiku is the cheapest Claude tier with native tool-use support, which matches the agent's workload (one summarisation call plus possible follow-up tool calls). Operators can override to Sonnet/Opus via `NEWS_AGENT_ANTHROPIC_MODEL_ID` or the top-level `--model` CLI flag.

The CLI exposes top-level `--provider` and `--model` flags that produce an immutable `Settings.model_copy(update=...)`; this lets users override per-invocation without mutating the source environment.

## Consequences

- New providers (e.g. OpenAI, Gemini) are added by writing one builder and one registry entry; the rest of the codebase is provider-agnostic because it only consumes a Strands `Model` object.
- Quality at the default Ollama setting depends on the chosen model. Documentation steers users toward `llama3.1` (tool-call capable). Smaller models can degrade structured-output parsing; the pipeline tolerates that with a graceful fallback in `_parse_markdown`.
- Haiku-as-default for Anthropic keeps the cost floor low; if quality regressions appear on the digest task, the fix is a single env var change, not a code change.

## Alternatives considered

- **Ollama-only:** simpler, but rules out cloud quality.
- **Always-Anthropic:** requires every contributor to have a paid key.
- **`if/elif` switch on provider:** rejected per the no-switch-statement rule; Strategy/Factory keeps it open for extension.
