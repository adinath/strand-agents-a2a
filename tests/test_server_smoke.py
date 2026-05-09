"""Smoke test: build_server returns a usable A2AServer with the right metadata."""

from __future__ import annotations

from news_agent.config import Settings
from news_agent.server import build_server


def test_build_server_constructs_a2aserver_with_skills() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    server = build_server(settings)

    assert server.host == settings.server_host
    assert server.port == settings.server_port
    assert server.public_agent_card.name
    assert server.public_agent_card.description
    skill_names = {s.name for s in server.public_agent_card.skills}
    assert {"summarize_recent_news", "list_recent_articles", "list_configured_sources"}.issubset(
        skill_names
    )
