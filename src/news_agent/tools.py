"""Strands tools exposed to the A2A-facing agent.

Tools are produced from a factory that closes over a Pipeline instance.
This keeps the Pipeline as the single source of truth for fetching/
summarising and avoids hidden module-level state.
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog
from strands import tool

from .pipeline import Pipeline

_log = structlog.get_logger(__name__)


def build_tools(pipeline: Pipeline) -> list[Any]:
    """Return Strands @tool callables wired to the given pipeline."""

    @tool
    def summarize_recent_news(hours: int = 24) -> str:
        """Fetch tech news from configured sources for the last N hours and summarise it.

        Args:
            hours: Time window in hours (1-168). Defaults to 24.

        Returns:
            A markdown digest with an Overview section and Headlines bullets.
        """
        digest = asyncio.run(pipeline.build_digest(window_hours=hours))
        _log.info("tool.summarize.completed", articles=digest.article_count, hours=hours)
        bullets_md = "\n".join(f"- {b}" for b in digest.bullets) if digest.bullets else "_(none)_"
        return (
            f"## Overview\n{digest.overview}\n\n"
            f"## Headlines\n{bullets_md}\n\n"
            f"_(Digest covers the last {digest.window_hours}h across "
            f"{digest.article_count} articles, generated at "
            f"{digest.generated_at.isoformat()}.)_"
        )

    @tool
    def list_recent_articles(hours: int = 24) -> str:
        """List raw article titles and URLs from the last N hours without summarising.

        Args:
            hours: Time window in hours (1-168). Defaults to 24.

        Returns:
            Plain-text bullet list of [source] title - url for each article.
        """
        articles = asyncio.run(pipeline.fetch_articles(window_hours=hours))
        if not articles:
            return f"No articles in the last {hours}h."
        return "\n".join(
            f"- [{a.source_name}] {a.title} - {a.url}" for a in articles
        )

    @tool
    def list_configured_sources() -> str:
        """List the news sources currently configured for this agent."""
        lines = [
            f"- {src.name} ({src.kind.value}) -> {src.url}"
            for src in pipeline._sources
        ]
        return "Configured sources:\n" + "\n".join(lines)

    return [summarize_recent_news, list_recent_articles, list_configured_sources]
