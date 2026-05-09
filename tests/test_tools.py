"""Strands tools must drive the Pipeline correctly.

Tools wrap async pipeline calls in `asyncio.run`, so we patch the underlying
Agent class to avoid hitting any real LLM.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from news_agent.config import Settings
from news_agent.domain import Article, Source, SourceKind
from news_agent.fetchers import Fetcher
from news_agent.pipeline import Pipeline
from news_agent.tools import build_tools


class StubFetcher:
    def __init__(self, articles: list[Article]) -> None:
        self._articles = articles

    async def fetch(self, _source: Source, _since: datetime, _client) -> list[Article]:
        return list(self._articles)


@pytest.fixture
def fixed_now() -> datetime:
    return datetime(2026, 5, 9, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def pipeline(fixed_now: datetime) -> Pipeline:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    article = Article(
        source_name="src",
        title="Hello world",
        url="https://example.com/hello",  # type: ignore[arg-type]
        published_at=fixed_now,
    )
    sources = (Source(name="src", kind=SourceKind.RSS, url="https://x.example/feed"),)  # type: ignore[arg-type]
    registry: dict[SourceKind, Fetcher] = {SourceKind.RSS: StubFetcher([article])}
    return Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry=registry,
        clock=lambda: fixed_now,
    )


def _invoke(tool, **kwargs):
    """Invoke a Strands @tool. Decorated callables expose the original via __wrapped__."""
    underlying = getattr(tool, "__wrapped__", None) or getattr(tool, "_tool_func", None) or tool
    return underlying(**kwargs)


def test_summarize_recent_news_tool_returns_markdown_digest(pipeline: Pipeline) -> None:
    tools = build_tools(pipeline)
    summarize = next(t for t in tools if getattr(t, "tool_name", "") == "summarize_recent_news")

    fake_response = "## Overview\nA quiet day.\n\n## Headlines\n- [src] Hello world - greets\n"
    with patch("news_agent.pipeline.Agent") as agent_cls:
        agent_cls.return_value.return_value = fake_response
        result = _invoke(summarize, hours=24)

    assert "Overview" in result
    assert "Hello world" in result


def test_list_recent_articles_tool_lists_articles(pipeline: Pipeline) -> None:
    tools = build_tools(pipeline)
    list_articles = next(t for t in tools if getattr(t, "tool_name", "") == "list_recent_articles")

    result = _invoke(list_articles, hours=24)

    assert "Hello world" in result
    assert "https://example.com/hello" in result


def test_list_configured_sources_tool_returns_source_list(pipeline: Pipeline) -> None:
    tools = build_tools(pipeline)
    list_sources = next(
        t for t in tools if getattr(t, "tool_name", "") == "list_configured_sources"
    )

    result = _invoke(list_sources)

    assert "src" in result
    assert "rss" in result
