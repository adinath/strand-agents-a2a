"""Configuration loaders.

Two layers:
    1. Settings  - environment variables (model provider, server bind, logging).
    2. Sources   - operator-controlled YAML file listing news sources.

If no YAML is provided we fall back to a single Hacker News default source so
the agent has something useful to do out of the box.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .domain import Source, SourceKind

DEFAULT_HN_SOURCE = Source(
    name="Hacker News (top)",
    kind=SourceKind.HACKER_NEWS,
    url="https://news.ycombinator.com",  # type: ignore[arg-type]
    max_items=30,
)


class ModelProvider(StrEnum):
    OLLAMA = "ollama"
    ANTHROPIC = "anthropic"


class ConfigError(RuntimeError):
    """Raised for any user-facing configuration problem."""


class Settings(BaseSettings):
    """Process-level settings, populated from env / .env.

    Secrets are wrapped in SecretStr so they never accidentally hit logs.
    """

    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    model_provider: ModelProvider = ModelProvider.OLLAMA

    ollama_host: Annotated[str, Field(min_length=1, max_length=512)] = "http://localhost:11434"
    ollama_model_id: Annotated[str, Field(min_length=1, max_length=128)] = "llama3.1"

    anthropic_api_key: SecretStr | None = None
    anthropic_model_id: Annotated[str, Field(min_length=1, max_length=128)] = "claude-haiku-4-5"
    anthropic_max_tokens: Annotated[int, Field(ge=256, le=8_192)] = 2_048

    sources_file: Path | None = None

    server_host: Annotated[str, Field(min_length=1, max_length=255)] = "127.0.0.1"
    server_port: Annotated[int, Field(ge=1, le=65_535)] = 9_000

    fetch_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10.0
    fetch_max_bytes: Annotated[int, Field(ge=1_024, le=10 * 1024 * 1024)] = 1 * 1024 * 1024
    default_window_hours: Annotated[int, Field(ge=1, le=168)] = 24

    log_level: Annotated[str, Field(pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")] = "INFO"


class _SourceFileEntry(BaseModel):
    name: str
    kind: SourceKind
    url: str
    max_items: int = 30


class _SourceFile(BaseModel):
    sources: list[_SourceFileEntry] = Field(default_factory=list)

    @field_validator("sources")
    @classmethod
    def _non_empty(cls, value: list[_SourceFileEntry]) -> list[_SourceFileEntry]:
        if not value:
            raise ValueError("sources list must not be empty")
        return value


def load_sources(path: Path | None) -> tuple[Source, ...]:
    """Load sources from YAML, or return the safe default."""
    if path is None:
        return (DEFAULT_HN_SOURCE,)

    if not path.is_file():
        raise ConfigError(f"sources file not found: {path}")

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"sources file root must be a mapping, got {type(raw).__name__}")

    try:
        parsed = _SourceFile.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"invalid sources schema: {exc}") from exc

    sources: list[Source] = []
    for entry in parsed.sources:
        try:
            sources.append(
                Source(
                    name=entry.name,
                    kind=entry.kind,
                    url=entry.url,  # type: ignore[arg-type]
                    max_items=entry.max_items,
                )
            )
        except ValidationError as exc:
            raise ConfigError(f"invalid source {entry.name!r}: {exc}") from exc

    seen: set[str] = set()
    deduped: list[Source] = []
    for source in sources:
        key = f"{source.kind}:{source.url}"
        if key in seen:
            continue
        seen.add(key)
        deduped.append(source)
    return tuple(deduped)
