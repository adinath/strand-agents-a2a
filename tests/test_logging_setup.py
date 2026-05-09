"""Logging redaction must scrub obvious secrets."""

from __future__ import annotations

import json

import structlog

from news_agent.logging_setup import configure_logging


def test_configure_logging_redacts_secret_keys(capsys) -> None:
    configure_logging("INFO")
    log = structlog.get_logger("test")

    log.info("event", api_key="sk-12345abcdefghi", note="hello")

    captured = capsys.readouterr().out.strip().splitlines()[-1]
    payload = json.loads(captured)
    assert payload["api_key"] == "***"
    assert payload["note"] == "hello"


def test_configure_logging_redacts_inline_token(capsys) -> None:
    configure_logging("INFO")
    log = structlog.get_logger("test")

    log.info("event", header="Authorization: Bearer abc.def.ghi")

    captured = capsys.readouterr().out.strip().splitlines()[-1]
    payload = json.loads(captured)
    assert "***" in payload["header"]
