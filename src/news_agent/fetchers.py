"""News fetchers (Strategy Pattern).

Each fetcher knows how to turn one Source into a list of Articles published
within a given time window. New source types are added by implementing
`Fetcher` and registering it in `FETCHER_REGISTRY` - no `if/elif` chain.
"""

from __future__ import annotations

import asyncio
import html
from collections.abc import Mapping
from datetime import UTC, datetime
from time import struct_time
from typing import Final, Protocol, runtime_checkable

import feedparser
import httpx
import structlog
from pydantic import HttpUrl

from .domain import MAX_SUMMARY_LEN, Article, Source, SourceKind
from .url_safety import assert_safe_url

_log = structlog.get_logger(__name__)

USER_AGENT: Final[str] = "news-agent/0.1 (+https://github.com/) python-httpx"
HN_API_ROOT: Final[str] = "https://hacker-news.firebaseio.com/v0"
HN_TOP_STORIES_URL: Final[str] = f"{HN_API_ROOT}/topstories.json"
HN_ITEM_URL_TEMPLATE: Final[str] = f"{HN_API_ROOT}/item/{{item_id}}.json"
HN_DISCUSSION_URL_TEMPLATE: Final[str] = "https://news.ycombinator.com/item?id={item_id}"
HN_FETCH_CONCURRENCY: Final[int] = 8


@runtime_checkable
class Fetcher(Protocol):
    """All fetchers obey this contract."""

    async def fetch(
        self,
        source: Source,
        since: datetime,
        client: httpx.AsyncClient,
    ) -> list[Article]: ...


class HackerNewsFetcher:
    """Pulls top-story items from the Hacker News Firebase API."""

    async def fetch(
        self,
        source: Source,
        since: datetime,
        client: httpx.AsyncClient,
    ) -> list[Article]:
        ids_response = await client.get(HN_TOP_STORIES_URL)
        ids_response.raise_for_status()
        story_ids = ids_response.json()
        if not isinstance(story_ids, list):
            raise ValueError("HN topstories response was not a list")

        candidate_ids = [int(item) for item in story_ids[: source.max_items * 3]]
        semaphore = asyncio.Semaphore(HN_FETCH_CONCURRENCY)

        async def _fetch_one(item_id: int) -> Article | None:
            async with semaphore:
                return await self._fetch_item(item_id, source, since, client)

        results = await asyncio.gather(
            *(_fetch_one(item_id) for item_id in candidate_ids),
            return_exceptions=True,
        )

        articles: list[Article] = []
        for outcome in results:
            if isinstance(outcome, BaseException):
                _log.warning("hn.item.failed", error=str(outcome))
                continue
            if outcome is not None:
                articles.append(outcome)
            if len(articles) >= source.max_items:
                break

        articles.sort(key=lambda art: art.published_at, reverse=True)
        return articles[: source.max_items]

    async def _fetch_item(
        self,
        item_id: int,
        source: Source,
        since: datetime,
        client: httpx.AsyncClient,
    ) -> Article | None:
        url = HN_ITEM_URL_TEMPLATE.format(item_id=item_id)
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()

        if not isinstance(payload, Mapping):
            return None
        if payload.get("type") != "story" or payload.get("dead") or payload.get("deleted"):
            return None

        published_at = datetime.fromtimestamp(int(payload["time"]), tz=UTC)
        if published_at < since:
            return None

        title = str(payload.get("title") or "").strip()
        if not title:
            return None

        external_url = payload.get("url")
        article_url = (
            external_url
            if isinstance(external_url, str) and external_url.strip()
            else HN_DISCUSSION_URL_TEMPLATE.format(item_id=item_id)
        )

        return Article(
            source_name=source.name,
            title=title,
            url=HttpUrl(article_url),
            published_at=published_at,
            author=_str_or_none(payload.get("by")),
            summary=None,
            score=int(payload.get("score") or 0),
        )


class RssFetcher:
    """Pulls items from any RSS or Atom feed via feedparser."""

    async def fetch(
        self,
        source: Source,
        since: datetime,
        client: httpx.AsyncClient,
    ) -> list[Article]:
        feed_url = str(source.url)
        assert_safe_url(feed_url)

        response = await client.get(feed_url, headers={"Accept": "application/rss+xml, */*"})
        response.raise_for_status()

        parsed = feedparser.parse(response.content)
        if parsed.bozo and not parsed.entries:
            raise ValueError(f"feed at {feed_url} is malformed: {parsed.bozo_exception!r}")

        articles: list[Article] = []
        for entry in parsed.entries[: source.max_items * 2]:
            article = self._entry_to_article(entry, source, since)
            if article is not None:
                articles.append(article)

        articles.sort(key=lambda art: art.published_at, reverse=True)
        return articles[: source.max_items]

    def _entry_to_article(
        self,
        entry: Mapping[str, object],
        source: Source,
        since: datetime,
    ) -> Article | None:
        title = _clean_text(entry.get("title"), limit=500)
        link = entry.get("link")
        if not title or not isinstance(link, str) or not link.strip():
            return None

        published_at = _entry_timestamp(entry)
        if published_at is None or published_at < since:
            return None

        summary = _clean_text(entry.get("summary"), limit=MAX_SUMMARY_LEN)
        author = _clean_text(entry.get("author"), limit=200)

        try:
            article_url = HttpUrl(link.strip())
        except ValueError:
            return None

        return Article(
            source_name=source.name,
            title=title,
            url=article_url,
            published_at=published_at,
            author=author or None,
            summary=summary or None,
            score=None,
        )


FETCHER_REGISTRY: Final[dict[SourceKind, Fetcher]] = {
    SourceKind.HACKER_NEWS: HackerNewsFetcher(),
    SourceKind.RSS: RssFetcher(),
}


def _str_or_none(value: object, *, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:limit]


def _clean_text(value: object, *, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return html.unescape(value).strip()[:limit]


def _entry_timestamp(entry: Mapping[str, object]) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        candidate = entry.get(key)
        if isinstance(candidate, struct_time):
            return datetime(*candidate[:6], tzinfo=UTC)
    return None
