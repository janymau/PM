# -*- coding: utf-8 -*-
"""Audience analytics helpers: bot filtering and path grouping.

Visitor counts are the project's adoption metric, so they must not be inflated
by crawlers/link-preview bots, and per-entity URLs must group into one page.
"""
from __future__ import annotations

from app.services.analytics import is_bot, normalize_path

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)


def test_real_browsers_are_not_bots():
    assert is_bot(CHROME) is False
    assert is_bot(IPHONE) is False


def test_missing_user_agent_is_treated_as_bot():
    assert is_bot(None) is True
    assert is_bot("") is True


def test_crawlers_and_link_preview_fetchers_are_bots():
    for ua in (
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
        "TelegramBot (like TwitterBot)",
        "WhatsApp/2.23.20.0 A",
        "facebookexternalhit/1.1",
        "python-requests/2.31.0",
        "curl/8.4.0",
        "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/126.0.0.0 Safari/537.36",
    ):
        assert is_bot(ua) is True, ua


def test_normalize_path_groups_uuid_entities():
    assert (
        normalize_path("/clinic/3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b") == "/clinic/:id"
    )
    assert (
        normalize_path("/service/3F2B8C1E-9A4D-4E6F-8B7A-1C2D3E4F5A6B") == "/service/:id"
    )


def test_normalize_path_groups_numeric_ids():
    assert normalize_path("/doctors/12345") == "/doctors/:id"


def test_normalize_path_drops_query_and_fragment():
    assert normalize_path("/search?q=глюкоза&city=Алматы#top") == "/search"


def test_normalize_path_strips_trailing_slash_but_keeps_root():
    assert normalize_path("/map/") == "/map"
    assert normalize_path("/") == "/"
    assert normalize_path("") == "/"


def test_normalize_path_is_length_capped():
    assert len(normalize_path("/" + "a" * 500)) <= 200
