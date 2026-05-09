"""Tests for the SSRF allow-list.

DNS is mocked here because the sandbox blocks getaddrinfo. The patches focus
on the *policy* (which IP families are allowed), not the resolver itself.
"""

from __future__ import annotations

import ipaddress
import socket

import pytest

from news_agent import url_safety
from news_agent.url_safety import UnsafeUrlError, assert_safe_url


def _stub_resolve(host: str, _port):
    mapping = {
        "news.ycombinator.com": "23.20.30.40",
        "example.com": "93.184.216.34",
    }
    if host not in mapping:
        raise socket.gaierror(8, "stubbed: unknown host")
    return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (mapping[host], 0))]


@pytest.fixture(autouse=True)
def _stub_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(url_safety.socket, "getaddrinfo", _stub_resolve)


def test_assert_safe_url_public_https_passes() -> None:
    assert_safe_url("https://news.ycombinator.com/")


def test_assert_safe_url_rejects_non_http_scheme() -> None:
    with pytest.raises(UnsafeUrlError, match="scheme"):
        assert_safe_url("ftp://example.com/feed")


def test_assert_safe_url_rejects_loopback_literal() -> None:
    with pytest.raises(UnsafeUrlError, match="not publicly routable"):
        assert_safe_url("http://127.0.0.1/feed")


def test_assert_safe_url_rejects_private_cidr() -> None:
    with pytest.raises(UnsafeUrlError, match="not publicly routable"):
        assert_safe_url("http://10.0.0.1/feed")


def test_assert_safe_url_rejects_link_local_metadata() -> None:
    with pytest.raises(UnsafeUrlError, match="not publicly routable"):
        assert_safe_url("http://169.254.169.254/latest/meta-data/")


def test_assert_safe_url_rejects_blocked_metadata_hostname() -> None:
    with pytest.raises(UnsafeUrlError, match="blocked"):
        assert_safe_url("http://metadata.google.internal/computeMetadata/v1/")


def test_assert_safe_url_rejects_missing_host() -> None:
    with pytest.raises(UnsafeUrlError, match="missing host"):
        assert_safe_url("http:///path")


def test_assert_safe_url_propagates_dns_failure_as_unsafe() -> None:
    with pytest.raises(UnsafeUrlError, match="cannot resolve"):
        assert_safe_url("http://does-not-exist.invalid/feed")


def test_resolve_returns_iplit_when_input_is_ip() -> None:
    addrs = url_safety._resolve("8.8.8.8")
    assert addrs == [ipaddress.ip_address("8.8.8.8")]
