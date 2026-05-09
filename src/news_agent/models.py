"""Model provider Factory.

Keeps Strands' provider classes behind a single `build_model` call so the
rest of the codebase never branches on provider type. Adding a new provider
means adding a builder function and a registry entry.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from strands.models.anthropic import AnthropicModel
from strands.models.ollama import OllamaModel

from .config import ConfigError, ModelProvider, Settings


def build_model(settings: Settings) -> Any:  # Strands Model has no public type alias
    """Return a Strands Model instance for the configured provider."""
    builder = _BUILDERS.get(settings.model_provider)
    if builder is None:
        raise ConfigError(f"unsupported model provider: {settings.model_provider!r}")
    return builder(settings)


def _build_ollama(settings: Settings) -> OllamaModel:
    return OllamaModel(
        host=settings.ollama_host,
        model_id=settings.ollama_model_id,
    )


def _build_anthropic(settings: Settings) -> AnthropicModel:
    if settings.anthropic_api_key is None:
        raise ConfigError(
            "NEWS_AGENT_ANTHROPIC_API_KEY must be set when MODEL_PROVIDER=anthropic"
        )
    return AnthropicModel(
        client_args={"api_key": settings.anthropic_api_key.get_secret_value()},
        max_tokens=settings.anthropic_max_tokens,
        model_id=settings.anthropic_model_id,
    )


_BUILDERS: dict[ModelProvider, Callable[[Settings], Any]] = {
    ModelProvider.OLLAMA: _build_ollama,
    ModelProvider.ANTHROPIC: _build_anthropic,
}
