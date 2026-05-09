"""Domain value-object invariants."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from news_agent.domain import Article, Digest, Source, SourceKind


def test_source_rejects_zero_max_items() -> None:
    with pytest.raises(ValidationError):
        Source(
            name="HN",
            kind=SourceKind.HACKER_NEWS,
            url="https://news.ycombinator.com",  # type: ignore[arg-type]
            max_items=0,
        )


def test_article_normalises_naive_datetime_to_utc() -> None:
    naive = datetime(2026, 5, 9, 12, 0, 0)

    article = Article(
        source_name="HN",
        title="t",
        url="https://x.example/a",  # type: ignore[arg-type]
        published_at=naive,
    )

    assert article.published_at.tzinfo == UTC


def test_article_rejects_oversized_title() -> None:
    too_long = "x" * 1_000

    with pytest.raises(ValidationError):
        Article(
            source_name="HN",
            title=too_long,
            url="https://x.example/a",  # type: ignore[arg-type]
            published_at=datetime.now(tz=UTC),
        )


def test_digest_article_count_matches_articles() -> None:
    article = Article(
        source_name="HN",
        title="t",
        url="https://x.example/a",  # type: ignore[arg-type]
        published_at=datetime.now(tz=UTC),
    )

    digest = Digest(
        generated_at=datetime.now(tz=UTC),
        window_hours=24,
        articles=(article,),
        overview="overview",
        bullets=("- t",),
    )

    assert digest.article_count == 1
