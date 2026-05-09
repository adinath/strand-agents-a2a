"""CLI entry point: `uv run news-agent <subcommand>`.

Subcommands:
    serve    Start the A2A server on the configured host/port.
    digest   Run the deterministic pipeline once and print the digest (no A2A).
    ask      Send a prompt to a running A2A server and print the response.
    card     Fetch the agent card from a running A2A server.

Top-level overrides:
    --provider {ollama,anthropic}   Override NEWS_AGENT_MODEL_PROVIDER.
    --model    <model_id>           Override the model id for the chosen provider.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any, NoReturn
from uuid import uuid4

import httpx
import structlog

from . import __version__
from .config import ConfigError, ModelProvider, Settings, load_sources
from .logging_setup import configure_logging
from .models import build_model
from .pipeline import Pipeline

_log = structlog.get_logger(__name__)

AGENT_CARD_PATH = "/.well-known/agent-card.json"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="news-agent", description="Tech news digest agent.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--provider",
        choices=[p.value for p in ModelProvider],
        default=None,
        help="Override the model provider (default: from NEWS_AGENT_MODEL_PROVIDER).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override the model id for the chosen provider.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="Start the A2A server.")

    digest = sub.add_parser("digest", help="Run a one-shot digest and print to stdout.")
    digest.add_argument("--hours", type=int, default=24, help="Time window in hours (1-168).")

    ask = sub.add_parser("ask", help="Send a prompt to a running A2A agent.")
    ask.add_argument("prompt", help="The user message to send.")
    ask.add_argument(
        "--url",
        default=None,
        help="A2A base URL (defaults to http://<server_host>:<server_port>/).",
    )

    card = sub.add_parser("card", help="Fetch the agent card from a running A2A server.")
    card.add_argument(
        "--url",
        default=None,
        help="A2A base URL (defaults to http://<server_host>:<server_port>/).",
    )

    return parser


def main(argv: list[str] | None = None) -> NoReturn:
    args = _build_parser().parse_args(argv)
    settings = _load_settings()
    settings = _apply_overrides(settings, provider=args.provider, model=args.model)
    configure_logging(settings.log_level)

    try:
        if args.command == "serve":
            from .server import run_server  # local import keeps CLI startup snappy

            run_server(settings)
        elif args.command == "digest":
            asyncio.run(_run_digest(settings, args.hours))
        elif args.command == "ask":
            asyncio.run(_run_ask(settings, args.prompt, args.url))
        elif args.command == "card":
            asyncio.run(_run_card(settings, args.url))
        else:  # pragma: no cover - argparse already enforces this
            raise SystemExit(2)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    raise SystemExit(0)


def _load_settings() -> Settings:
    try:
        return Settings()
    except Exception as exc:  # pydantic validation errors include the offending field
        print(f"invalid settings: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _apply_overrides(
    settings: Settings,
    *,
    provider: str | None,
    model: str | None,
) -> Settings:
    """Return a new Settings with CLI overrides applied. Settings is immutable."""
    if provider is None and model is None:
        return settings

    updates: dict[str, Any] = {}
    chosen_provider = ModelProvider(provider) if provider else settings.model_provider
    if provider is not None:
        updates["model_provider"] = chosen_provider
    if model is not None:
        if chosen_provider == ModelProvider.OLLAMA:
            updates["ollama_model_id"] = model
        elif chosen_provider == ModelProvider.ANTHROPIC:
            updates["anthropic_model_id"] = model

    return settings.model_copy(update=updates)


async def _run_digest(settings: Settings, hours: int) -> None:
    sources = load_sources(settings.sources_file)
    model = build_model(settings)
    pipeline = Pipeline(sources=sources, model=model, settings=settings)
    digest = await pipeline.build_digest(window_hours=hours)

    bullets_md = "\n".join(f"- {b}" for b in digest.bullets) if digest.bullets else "- (none)"
    print(f"## Overview\n{digest.overview}\n")
    print(f"## Headlines\n{bullets_md}\n")
    print(
        f"_Window {digest.window_hours}h | {digest.article_count} articles | "
        f"generated {digest.generated_at.isoformat()}_"
    )


async def _run_ask(settings: Settings, prompt: str, url: str | None) -> None:
    base_url = _resolve_base_url(settings, url)
    target = base_url.rstrip("/") + "/"

    payload = {
        "jsonrpc": "2.0",
        "id": str(uuid4()),
        "method": "message/send",
        "params": {
            "message": {
                "messageId": str(uuid4()),
                "role": "user",
                "parts": [{"kind": "text", "text": prompt}],
            }
        },
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        response = await client.post(target, json=payload)
        response.raise_for_status()
        body = response.json()

    text = _extract_a2a_text(body)
    print(text)


async def _run_card(settings: Settings, url: str | None) -> None:
    base_url = _resolve_base_url(settings, url)
    target = base_url.rstrip("/") + AGENT_CARD_PATH

    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0)) as client:
        response = await client.get(target)
        response.raise_for_status()
        card = response.json()

    print(json.dumps(card, indent=2, sort_keys=True))


def _resolve_base_url(settings: Settings, override: str | None) -> str:
    return override or f"http://{settings.server_host}:{settings.server_port}"


def _extract_a2a_text(body: dict) -> str:
    result = body.get("result") or {}
    if isinstance(result, dict):
        for container_key in ("status", "artifact"):
            container = result.get(container_key) or {}
            if isinstance(container, dict):
                message = container.get("message")
                if isinstance(message, dict):
                    parts = message.get("parts") or []
                    text = _join_text_parts(parts)
                    if text:
                        return text
        artifacts = result.get("artifacts") or []
        if isinstance(artifacts, list):
            for artifact in artifacts:
                parts = (artifact or {}).get("parts") or []
                text = _join_text_parts(parts)
                if text:
                    return text
    return str(body)


def _join_text_parts(parts: list) -> str:
    chunks = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("kind") == "text"]
    return "\n".join(c for c in chunks if c)


if __name__ == "__main__":  # pragma: no cover
    main()
