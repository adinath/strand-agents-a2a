"""Config + sources YAML loader."""

from __future__ import annotations

from pathlib import Path

import pytest

from news_agent.config import DEFAULT_HN_SOURCE, ConfigError, load_sources
from news_agent.domain import SourceKind


def test_load_sources_returns_default_when_path_is_none() -> None:
    sources = load_sources(None)

    assert sources == (DEFAULT_HN_SOURCE,)


def test_load_sources_parses_valid_yaml(tmp_path: Path) -> None:
    yaml_path = tmp_path / "sources.yaml"
    yaml_path.write_text(
        """
sources:
  - name: HN Top
    kind: hacker_news
    url: https://news.ycombinator.com
    max_items: 10
  - name: TechCrunch
    kind: rss
    url: https://techcrunch.com/feed/
        """,
        encoding="utf-8",
    )

    sources = load_sources(yaml_path)

    assert [s.name for s in sources] == ["HN Top", "TechCrunch"]
    assert sources[0].kind == SourceKind.HACKER_NEWS
    assert sources[1].kind == SourceKind.RSS


def test_load_sources_dedupes_by_kind_and_url(tmp_path: Path) -> None:
    yaml_path = tmp_path / "sources.yaml"
    yaml_path.write_text(
        """
sources:
  - name: HN A
    kind: hacker_news
    url: https://news.ycombinator.com
  - name: HN B
    kind: hacker_news
    url: https://news.ycombinator.com
        """,
        encoding="utf-8",
    )

    sources = load_sources(yaml_path)

    assert len(sources) == 1


def test_load_sources_raises_for_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_sources(tmp_path / "nope.yaml")


def test_load_sources_raises_for_invalid_yaml(tmp_path: Path) -> None:
    yaml_path = tmp_path / "broken.yaml"
    yaml_path.write_text(": : :", encoding="utf-8")

    with pytest.raises(ConfigError):
        load_sources(yaml_path)


def test_load_sources_raises_for_empty_sources_list(tmp_path: Path) -> None:
    yaml_path = tmp_path / "empty.yaml"
    yaml_path.write_text("sources: []\n", encoding="utf-8")

    with pytest.raises(ConfigError):
        load_sources(yaml_path)
