"""Shared fixtures.

Keep helpers here so tests stay short and readable. Fakes are immutable and
deterministic so tests are atomic.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from news_agent.config import Settings
from news_agent.domain import Article, Source, SourceKind


@pytest.fixture
def fixed_now() -> datetime:
    return datetime(2026, 5, 9, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        fetch_timeout_seconds=5.0,
        default_window_hours=24,
    )


@pytest.fixture
def hn_source() -> Source:
    return Source(
        name="Hacker News",
        kind=SourceKind.HACKER_NEWS,
        url="https://news.ycombinator.com",  # type: ignore[arg-type]
        max_items=2,
    )


@pytest.fixture
def rss_source() -> Source:
    return Source(
        name="Example RSS",
        kind=SourceKind.RSS,
        url="https://example.com/feed.xml",  # type: ignore[arg-type]
        max_items=5,
    )


@pytest.fixture
def sample_article(fixed_now: datetime) -> Article:
    return Article(
        source_name="Hacker News",
        title="Rust 2026 released",
        url="https://example.com/rust-2026",  # type: ignore[arg-type]
        published_at=fixed_now,
        author="ferris",
        summary="A new Rust edition is out.",
        score=345,
    )


class FakeAgent:
    """Stand-in for a Strands Agent that always returns a canned response."""

    def __init__(self, response_text: str) -> None:
        self._response_text = response_text

    def __call__(self, _prompt: str) -> str:
        return self._response_text


class FakeModel:
    """Stand-in model. Not actually used because Pipeline._summarise builds an Agent;
    we patch that path instead. Provided here for completeness."""
