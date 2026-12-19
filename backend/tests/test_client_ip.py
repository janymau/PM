# -*- coding: utf-8 -*-
"""Real client IP resolution behind the Nginx reverse proxy.

Rate limits are keyed by IP. Behind the proxy every request arrives from the
proxy's address, so without X-Real-IP all users would share one bucket.
"""
from __future__ import annotations

from types import SimpleNamespace

from app.core.client_ip import client_ip


def _request(headers: dict[str, str] | None = None, peer: str | None = "172.18.0.5"):
    client = SimpleNamespace(host=peer) if peer else None
    return SimpleNamespace(headers=headers or {}, client=client)


def test_uses_x_real_ip_set_by_the_proxy():
    assert client_ip(_request({"x-real-ip": "203.0.113.7"})) == "203.0.113.7"


def test_falls_back_to_peer_address_without_proxy_header():
    assert client_ip(_request(peer="198.51.100.4")) == "198.51.100.4"


def test_ignores_blank_header():
    assert client_ip(_request({"x-real-ip": "   "}, peer="198.51.100.4")) == "198.51.100.4"


def test_ignores_header_that_is_not_an_ip_address():
    req = _request({"x-real-ip": "not-an-ip; DROP TABLE"}, peer="198.51.100.4")
    assert client_ip(req) == "198.51.100.4"


def test_supports_ipv6():
    assert client_ip(_request({"x-real-ip": "2001:db8::1"})) == "2001:db8::1"


def test_unknown_when_nothing_is_available():
    assert client_ip(_request(peer=None)) == "unknown"
