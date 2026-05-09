"""SSRF defence in depth.

Source URLs come from an operator-controlled YAML, but a misconfigured or
malicious entry could still point at internal services or cloud metadata.
This module is the single chokepoint that says "yes, this URL may be fetched".
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})

_BLOCKED_HOSTS: frozenset[str] = frozenset(
    {
        "metadata.google.internal",
        "metadata.goog",
    }
)


class UnsafeUrlError(ValueError):
    """Raised when a URL violates the SSRF allow-list."""


def assert_safe_url(raw_url: str) -> None:
    """Raise UnsafeUrlError if the URL is unsafe to fetch.

    Rules:
        1. Scheme must be http or https.
        2. Host must be present and non-empty.
        3. Host must not be a known cloud-metadata hostname.
        4. Resolved IPs must not be private/loopback/link-local/multicast/reserved.
    """
    parsed = urlparse(raw_url)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"scheme {parsed.scheme!r} not allowed")

    host = (parsed.hostname or "").lower()
    if not host:
        raise UnsafeUrlError("missing host")

    if host in _BLOCKED_HOSTS:
        raise UnsafeUrlError(f"host {host!r} is blocked")

    for resolved in _resolve(host):
        if _is_disallowed_ip(resolved):
            raise UnsafeUrlError(f"resolved IP {resolved} is not publicly routable")


def _resolve(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        ipaddress.ip_address(host)
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"cannot resolve host {host!r}") from exc

    out: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for family, _socktype, _proto, _canon, sockaddr in infos:
        if family == socket.AF_INET:
            out.append(ipaddress.IPv4Address(sockaddr[0]))
        elif family == socket.AF_INET6:
            addr = sockaddr[0].split("%", 1)[0]
            out.append(ipaddress.IPv6Address(addr))
    if not out:
        raise UnsafeUrlError(f"no IPs resolved for {host!r}")
    return out


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )
