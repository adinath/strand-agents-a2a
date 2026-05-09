"""RssFetcher with respx-mocked HTTP.

The SSRF allow-list issues a real DNS lookup which is blocked in the test
sandbox; we patch it to a no-op since the protection itself has its own
unit tests in test_url_safety.py.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from news_agent.domain import Source, SourceKind
from news_agent.fetchers import USER_AGENT, RssFetcher

FRESH_RSS = """<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Example</title>
    <item>
      <title>Fresh Headline</title>
      <link>https://example.com/fresh</link>
      <pubDate>{fresh_pubdate}</pubDate>
      <description>A fresh story.</description>
      <author>alice@example.com (Alice)</author>
    </item>
    <item>
      <title>Stale Headline</title>
      <link>https://example.com/stale</link>
      <pubDate>{stale_pubdate}</pubDate>
      <description>An old story.</description>
    </item>
  </channel>
</rss>
"""


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(5.0), headers={"User-Agent": USER_AGENT})


@pytest.fixture(autouse=True)
def _stub_assert_safe_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("news_agent.fetchers.assert_safe_url", lambda _url: None)


@pytest.fixture
def rss_source() -> Source:
    return Source(
        name="Example RSS",
        kind=SourceKind.RSS,
        url="https://example.com/feed.xml",  # type: ignore[arg-type]
        max_items=10,
    )


@respx.mock
async def test_rss_fetcher_returns_only_recent(rss_source: Source) -> None:
    now = datetime.now(tz=UTC).replace(microsecond=0)
    fresh = (now - timedelta(hours=1)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    stale = (now - timedelta(days=3)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    body = FRESH_RSS.format(fresh_pubdate=fresh, stale_pubdate=stale)
    respx.get(str(rss_source.url)).respond(text=body, content_type="application/rss+xml")

    async with _client() as client:
        articles = await RssFetcher().fetch(
            rss_source,
            since=now - timedelta(hours=24),
            client=client,
        )

    assert [a.title for a in articles] == ["Fresh Headline"]
    assert articles[0].source_name == "Example RSS"


@respx.mock
async def test_rss_fetcher_raises_on_unparseable_feed(rss_source: Source) -> None:
    respx.get(str(rss_source.url)).respond(text="not a feed", content_type="text/html")

    async with _client() as client:
        with pytest.raises(ValueError, match="malformed"):
            await RssFetcher().fetch(
                rss_source,
                since=datetime.now(tz=UTC) - timedelta(hours=24),
                client=client,
            )
