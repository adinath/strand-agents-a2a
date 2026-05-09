"""HackerNewsFetcher with respx-mocked HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from news_agent.domain import Source, SourceKind
from news_agent.fetchers import HN_API_ROOT, USER_AGENT, HackerNewsFetcher


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(5.0),
        headers={"User-Agent": USER_AGENT},
    )


@pytest.fixture
def hn_source() -> Source:
    return Source(
        name="Hacker News",
        kind=SourceKind.HACKER_NEWS,
        url="https://news.ycombinator.com",  # type: ignore[arg-type]
        max_items=2,
    )


@respx.mock
async def test_hn_fetcher_returns_recent_stories(hn_source: Source) -> None:
    now = datetime.now(tz=UTC)
    fresh_ts = int(now.timestamp())
    stale_ts = int((now - timedelta(days=3)).timestamp())

    respx.get(f"{HN_API_ROOT}/topstories.json").respond(json=[1, 2, 3])
    respx.get(f"{HN_API_ROOT}/item/1.json").respond(
        json={
            "type": "story",
            "title": "Fresh Story",
            "url": "https://example.com/fresh",
            "by": "alice",
            "time": fresh_ts,
            "score": 100,
        }
    )
    respx.get(f"{HN_API_ROOT}/item/2.json").respond(
        json={
            "type": "story",
            "title": "Stale Story",
            "url": "https://example.com/stale",
            "by": "bob",
            "time": stale_ts,
            "score": 50,
        }
    )
    respx.get(f"{HN_API_ROOT}/item/3.json").respond(
        json={
            "type": "story",
            "title": "Other Fresh",
            "url": "https://example.com/other",
            "by": "carol",
            "time": fresh_ts - 60,
            "score": 75,
        }
    )

    async with _client() as client:
        articles = await HackerNewsFetcher().fetch(
            hn_source,
            since=now - timedelta(hours=24),
            client=client,
        )

    assert [a.title for a in articles] == ["Fresh Story", "Other Fresh"]


@respx.mock
async def test_hn_fetcher_falls_back_to_discussion_url_when_url_missing(hn_source: Source) -> None:
    now = datetime.now(tz=UTC)
    respx.get(f"{HN_API_ROOT}/topstories.json").respond(json=[42])
    respx.get(f"{HN_API_ROOT}/item/42.json").respond(
        json={
            "type": "story",
            "title": "Ask HN: Anything?",
            "by": "dave",
            "time": int(now.timestamp()),
            "score": 5,
        }
    )

    async with _client() as client:
        articles = await HackerNewsFetcher().fetch(
            hn_source,
            since=now - timedelta(hours=24),
            client=client,
        )

    assert len(articles) == 1
    assert "item?id=42" in str(articles[0].url)


@respx.mock
async def test_hn_fetcher_skips_dead_and_deleted(hn_source: Source) -> None:
    now = datetime.now(tz=UTC)
    respx.get(f"{HN_API_ROOT}/topstories.json").respond(json=[1, 2])
    respx.get(f"{HN_API_ROOT}/item/1.json").respond(
        json={"type": "story", "title": "x", "time": int(now.timestamp()), "dead": True}
    )
    respx.get(f"{HN_API_ROOT}/item/2.json").respond(
        json={"type": "story", "title": "y", "time": int(now.timestamp()), "deleted": True}
    )

    async with _client() as client:
        articles = await HackerNewsFetcher().fetch(
            hn_source, since=now - timedelta(hours=24), client=client
        )

    assert articles == []
