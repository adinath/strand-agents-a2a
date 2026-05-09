"""Domain value objects.

Pure data + invariants. No I/O, no framework imports beyond Pydantic.
Everything is frozen (immutable) so Articles cannot be tampered with mid-pipeline.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

MAX_TITLE_LEN = 500
MAX_SUMMARY_LEN = 4_000
MAX_AUTHOR_LEN = 200
MAX_SOURCE_NAME_LEN = 100


class SourceKind(StrEnum):
    """Discriminator for which fetcher strategy handles a Source."""

    HACKER_NEWS = "hacker_news"
    RSS = "rss"


class Source(BaseModel):
    """A configured news source. URL is validated at parse time."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=MAX_SOURCE_NAME_LEN)]
    kind: SourceKind
    url: HttpUrl
    max_items: Annotated[int, Field(ge=1, le=100)] = 30


class Article(BaseModel):
    """A single fetched article. Treated as untrusted content downstream."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    source_name: Annotated[str, Field(min_length=1, max_length=MAX_SOURCE_NAME_LEN)]
    title: Annotated[str, Field(min_length=1, max_length=MAX_TITLE_LEN)]
    url: HttpUrl
    published_at: datetime
    author: Annotated[str | None, Field(default=None, max_length=MAX_AUTHOR_LEN)] = None
    summary: Annotated[str | None, Field(default=None, max_length=MAX_SUMMARY_LEN)] = None
    score: Annotated[int | None, Field(default=None, ge=0)] = None

    @field_validator("published_at")
    @classmethod
    def _ensure_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class Digest(BaseModel):
    """The output artefact: an LLM-authored summary plus its inputs for auditability."""

    model_config = ConfigDict(frozen=True)

    generated_at: datetime
    window_hours: Annotated[int, Field(ge=1, le=168)]
    articles: tuple[Article, ...]
    overview: Annotated[str, Field(min_length=1, max_length=8_000)]
    bullets: tuple[str, ...]

    @property
    def article_count(self) -> int:
        return len(self.articles)
