"""Structured logging configuration.

Emits one JSON object per log line so SIEM/Datadog/Splunk can ingest directly.
A regex-based redactor strips obvious secrets that may have leaked into log
arguments (API keys, bearer tokens, secret-like values).
"""

from __future__ import annotations

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_REDACTED = "***"

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)

_SECRET_KEY_HINTS: frozenset[str] = frozenset(
    {"api_key", "apikey", "authorization", "token", "secret", "password", "anthropic_api_key"}
)


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        for pattern in _SECRET_PATTERNS:
            value = pattern.sub(_REDACTED, value)
        return value
    if isinstance(value, MutableMapping):
        return {k: (_REDACTED if k.lower() in _SECRET_KEY_HINTS else _redact_value(v))
                for k, v in value.items()}
    if isinstance(value, list | tuple):
        cleaned = [_redact_value(item) for item in value]
        return type(value)(cleaned)
    return value


def _redactor(
    _logger: Any,
    _name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        if key.lower() in _SECRET_KEY_HINTS:
            event_dict[key] = _REDACTED
        else:
            event_dict[key] = _redact_value(event_dict[key])
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    """Configure stdlib + structlog to emit JSON with secret redaction."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    logging.basicConfig(
        level=log_level,
        format="%(message)s",
        force=True,
    )

    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redactor,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        cache_logger_on_first_use=True,
    )
