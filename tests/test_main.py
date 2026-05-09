"""CLI dispatcher: argument parsing + a2a response extraction + overrides + card."""

from __future__ import annotations

import asyncio

import pytest
import respx

from news_agent.__main__ import (
    AGENT_CARD_PATH,
    _apply_overrides,
    _build_parser,
    _extract_a2a_text,
    _join_text_parts,
    _resolve_base_url,
    _run_card,
)
from news_agent.config import ModelProvider, Settings


def test_parser_requires_subcommand() -> None:
    parser = _build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args([])


def test_parser_digest_defaults_to_24h() -> None:
    parser = _build_parser()

    args = parser.parse_args(["digest"])

    assert args.command == "digest"
    assert args.hours == 24


def test_parser_ask_requires_prompt() -> None:
    parser = _build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["ask"])


def test_parser_ask_with_prompt_and_url() -> None:
    parser = _build_parser()

    args = parser.parse_args(["ask", "hi", "--url", "http://localhost:9000"])

    assert args.prompt == "hi"
    assert args.url == "http://localhost:9000"


def test_join_text_parts_skips_non_text_kinds() -> None:
    parts = [{"kind": "text", "text": "hello"}, {"kind": "data", "data": "ignored"}]

    assert _join_text_parts(parts) == "hello"


def test_extract_a2a_text_pulls_from_status_message() -> None:
    body = {
        "result": {
            "status": {
                "message": {
                    "parts": [{"kind": "text", "text": "ok"}]
                }
            }
        }
    }

    assert _extract_a2a_text(body) == "ok"


def test_extract_a2a_text_pulls_from_artifacts() -> None:
    body = {
        "result": {
            "artifacts": [
                {"parts": [{"kind": "text", "text": "from-artifact"}]}
            ]
        }
    }

    assert _extract_a2a_text(body) == "from-artifact"


def test_extract_a2a_text_falls_back_to_string() -> None:
    body = {"jsonrpc": "2.0", "id": "x", "error": {"code": -1, "message": "boom"}}

    assert "boom" in _extract_a2a_text(body)


def test_parser_accepts_provider_and_model_overrides() -> None:
    parser = _build_parser()

    args = parser.parse_args(
        ["--provider", "anthropic", "--model", "claude-haiku-4-5", "digest", "--hours", "12"]
    )

    assert args.provider == "anthropic"
    assert args.model == "claude-haiku-4-5"
    assert args.command == "digest"
    assert args.hours == 12


def test_parser_card_subcommand_with_url() -> None:
    parser = _build_parser()

    args = parser.parse_args(["card", "--url", "http://localhost:9000"])

    assert args.command == "card"
    assert args.url == "http://localhost:9000"


def test_parser_rejects_unknown_provider() -> None:
    parser = _build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["--provider", "openai", "serve"])


def test_apply_overrides_returns_same_settings_when_no_flags() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    result = _apply_overrides(settings, provider=None, model=None)

    assert result is settings


def test_apply_overrides_switches_provider_to_anthropic() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    result = _apply_overrides(settings, provider="anthropic", model=None)

    assert result.model_provider == ModelProvider.ANTHROPIC
    assert result.anthropic_model_id == "claude-haiku-4-5"


def test_apply_overrides_routes_model_to_active_provider() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    anthropic = _apply_overrides(settings, provider="anthropic", model="claude-opus-4-7")
    ollama = _apply_overrides(settings, provider="ollama", model="qwen2.5")

    assert anthropic.anthropic_model_id == "claude-opus-4-7"
    assert ollama.ollama_model_id == "qwen2.5"


def test_apply_overrides_with_only_model_uses_existing_provider() -> None:
    settings = Settings(_env_file=None, model_provider=ModelProvider.ANTHROPIC)  # type: ignore[call-arg]

    result = _apply_overrides(settings, provider=None, model="claude-haiku-4-5")

    assert result.model_provider == ModelProvider.ANTHROPIC
    assert result.anthropic_model_id == "claude-haiku-4-5"


def test_resolve_base_url_uses_settings_when_override_missing() -> None:
    settings = Settings(_env_file=None, server_host="0.0.0.0", server_port=8080)  # type: ignore[call-arg]  # noqa: S104 - test value, not a runtime bind

    assert _resolve_base_url(settings, None) == "http://0.0.0.0:8080"


def test_resolve_base_url_prefers_override() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert _resolve_base_url(settings, "http://example.com:1234") == "http://example.com:1234"


def test_settings_default_anthropic_model_is_haiku() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.anthropic_model_id == "claude-haiku-4-5"


@respx.mock
def test_run_card_fetches_and_prints_agent_card(capsys) -> None:
    settings = Settings(_env_file=None, server_host="127.0.0.1", server_port=9000)  # type: ignore[call-arg]
    expected_card = {
        "name": "Tech News Digest Agent",
        "description": "summarises tech news",
        "version": "0.1.0",
        "url": "http://127.0.0.1:9000/",
        "skills": [{"name": "summarize_recent_news", "id": "summarize_recent_news"}],
    }
    respx.get(f"http://127.0.0.1:9000{AGENT_CARD_PATH}").respond(json=expected_card)

    asyncio.run(_run_card(settings, url=None))

    output = capsys.readouterr().out
    assert "Tech News Digest Agent" in output
    assert "summarize_recent_news" in output


@respx.mock
def test_run_card_respects_url_override(capsys) -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    respx.get(f"http://other-host:1111{AGENT_CARD_PATH}").respond(
        json={"name": "Other Agent", "description": "", "version": "0.0.1", "url": ""}
    )

    asyncio.run(_run_card(settings, url="http://other-host:1111"))

    output = capsys.readouterr().out
    assert "Other Agent" in output
