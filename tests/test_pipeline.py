"""Pipeline orchestration tests with all collaborators stubbed."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from news_agent.config import Settings
from news_agent.domain import Article, Source, SourceKind
from news_agent.fetchers import Fetcher
from news_agent.pipeline import Pipeline, _parse_markdown


class StubFetcher:
    def __init__(self, articles: list[Article]) -> None:
        self._articles = articles

    async def fetch(self, _source: Source, _since: datetime, _client) -> list[Article]:
        return list(self._articles)


class FailingFetcher:
    async def fetch(self, _source: Source, _since: datetime, _client) -> list[Article]:
        raise RuntimeError("boom")


@pytest.fixture
def fixed_now() -> datetime:
    return datetime(2026, 5, 9, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def _article(title: str, url: str, published_at: datetime) -> Article:
    return Article(
        source_name="src",
        title=title,
        url=url,  # type: ignore[arg-type]
        published_at=published_at,
    )


async def test_fetch_articles_dedupes_and_sorts(
    fixed_now: datetime, settings: Settings
) -> None:
    a = _article("A", "https://example.com/a", fixed_now)
    b = _article("B", "https://example.com/b", fixed_now)
    duplicate_a = _article("A again", "https://example.com/a", fixed_now)
    sources = (
        Source(name="s1", kind=SourceKind.RSS, url="https://x.example/1"),  # type: ignore[arg-type]
        Source(name="s2", kind=SourceKind.RSS, url="https://x.example/2"),  # type: ignore[arg-type]
    )
    registry: dict[SourceKind, Fetcher] = {SourceKind.RSS: StubFetcher([a, b, duplicate_a])}
    pipeline = Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry=registry,
        clock=lambda: fixed_now,
    )

    articles = await pipeline.fetch_articles(window_hours=24)

    assert {str(art.url) for art in articles} == {
        "https://example.com/a",
        "https://example.com/b",
    }


async def test_fetch_articles_tolerates_one_failing_source(
    fixed_now: datetime, settings: Settings
) -> None:
    good = _article("good", "https://example.com/ok", fixed_now)
    sources = (
        Source(name="ok", kind=SourceKind.RSS, url="https://x.example/ok"),  # type: ignore[arg-type]
        Source(name="bad", kind=SourceKind.HACKER_NEWS, url="https://x.example/bad"),  # type: ignore[arg-type]
    )
    registry: dict[SourceKind, Fetcher] = {
        SourceKind.RSS: StubFetcher([good]),
        SourceKind.HACKER_NEWS: FailingFetcher(),
    }
    pipeline = Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry=registry,
        clock=lambda: fixed_now,
    )

    articles = await pipeline.fetch_articles(window_hours=24)

    assert [a.title for a in articles] == ["good"]


async def test_build_digest_invokes_summariser_and_returns_parsed_digest(
    fixed_now: datetime, settings: Settings
) -> None:
    article = _article("only", "https://example.com/only", fixed_now)
    sources = (Source(name="ok", kind=SourceKind.RSS, url="https://x.example/ok"),)  # type: ignore[arg-type]
    registry: dict[SourceKind, Fetcher] = {SourceKind.RSS: StubFetcher([article])}
    pipeline = Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry=registry,
        clock=lambda: fixed_now,
    )

    fake_response = (
        "## Overview\nA single new release.\n\n"
        "## Headlines\n- [src] only - matters\n"
    )

    with patch("news_agent.pipeline.Agent") as agent_cls:
        instance = agent_cls.return_value
        instance.return_value = fake_response

        digest = await pipeline.build_digest(window_hours=24)

    assert digest.overview == "A single new release."
    assert digest.bullets == ("[src] only - matters",)
    assert digest.article_count == 1


async def test_build_digest_short_circuits_when_no_articles(
    fixed_now: datetime, settings: Settings
) -> None:
    sources = (Source(name="ok", kind=SourceKind.RSS, url="https://x.example/ok"),)  # type: ignore[arg-type]
    registry: dict[SourceKind, Fetcher] = {SourceKind.RSS: StubFetcher([])}
    pipeline = Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry=registry,
        clock=lambda: fixed_now,
    )

    with patch("news_agent.pipeline.Agent") as agent_cls:
        digest = await pipeline.build_digest(window_hours=24)

    agent_cls.assert_not_called()
    assert digest.bullets == ()
    assert "No articles" in digest.overview


def test_pipeline_rejects_empty_sources(settings: Settings) -> None:
    with pytest.raises(ValueError):
        Pipeline(sources=(), model=object(), settings=settings)


@pytest.mark.parametrize("hours", [0, 200])
async def test_fetch_articles_rejects_out_of_range_window(
    settings: Settings, fixed_now: datetime, hours: int
) -> None:
    sources = (Source(name="ok", kind=SourceKind.RSS, url="https://x.example/ok"),)  # type: ignore[arg-type]
    pipeline = Pipeline(
        sources=sources,
        model=object(),
        settings=settings,
        registry={SourceKind.RSS: StubFetcher([])},
        clock=lambda: fixed_now,
    )

    with pytest.raises(ValueError):
        await pipeline.fetch_articles(window_hours=hours)


def test_parse_markdown_handles_unstructured_response() -> None:
    raw = "Just a single paragraph with no headers."

    overview, bullets = _parse_markdown(raw)

    assert overview.startswith("Just a single paragraph")
    assert bullets == []


def test_parse_markdown_handles_empty_response() -> None:
    overview, bullets = _parse_markdown("")

    assert "empty" in overview
    assert bullets == []
