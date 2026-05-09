"""Model factory tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from news_agent.config import ConfigError, ModelProvider, Settings
from news_agent.models import build_model


def test_build_model_returns_ollama_by_default() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    model = build_model(settings)

    assert model.__class__.__name__ == "OllamaModel"


def test_build_model_anthropic_requires_api_key() -> None:
    settings = Settings(_env_file=None, model_provider=ModelProvider.ANTHROPIC)  # type: ignore[call-arg]

    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        build_model(settings)


def test_build_model_anthropic_with_key() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        model_provider=ModelProvider.ANTHROPIC,
        anthropic_api_key=SecretStr("sk-test-token-1234567890"),
    )

    model = build_model(settings)

    assert model.__class__.__name__ == "AnthropicModel"
