"""Audience analytics — anonymous, first-party usage tracking.

Answers "how many real people use the product": unique visitors, returning
visitors, page views, top pages and top searches. Privacy by design: a visitor is
a random id generated in the browser; no IP address, e-mail or name is stored.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import Date, cast, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AnalyticsEvent
from app.schemas import AudienceStats, DailyAudience, EventCount, PageStat

REPORT_TIMEZONE = "Asia/Almaty"
MAX_PATH_LENGTH = 200
TOP_LIMIT = 10

_BOT_MARKERS = (
    "bot", "crawl", "spider", "slurp", "headless", "preview", "facebookexternalhit",
    "whatsapp", "curl/", "wget/", "python-requests", "python-httpx", "httpx", "go-http",
    "java/", "okhttp", "axios", "node-fetch", "lighthouse", "pingdom", "uptime", "monitor",
)
_UUID_SEGMENT = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)
_NUMERIC_SEGMENT = re.compile(r"^\d+$")


def is_bot(user_agent: str | None) -> bool:
    """True for crawlers, link-preview fetchers and scripts — never counted as users."""
    ua = (user_agent or "").strip().lower()
    if not ua:
        return True
    return any(marker in ua for marker in _BOT_MARKERS)


def normalize_path(path: str | None) -> str:
    """Group per-entity URLs into one page: /clinic/<uuid> -> /clinic/:id."""
    raw = (path or "").split("?", 1)[0].split("#", 1)[0]
    segments = [
        ":id" if _UUID_SEGMENT.match(seg) or _NUMERIC_SEGMENT.match(seg) else seg
        for seg in raw.split("/")
        if seg
    ]
    return ("/" + "/".join(segments))[:MAX_PATH_LENGTH]


def _local_day():
    return cast(func.timezone(REPORT_TIMEZONE, AnalyticsEvent.created_at), Date)


async def get_audience_stats(db: AsyncSession, days: int) -> AudienceStats:
    """Aggregate audience metrics; the daily series covers the last `days` days."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    visitors = func.count(distinct(AnalyticsEvent.visitor_id))
    is_pageview = AnalyticsEvent.event == "pageview"

    async def scalar(stmt) -> int:
        return int((await db.execute(stmt)).scalar_one() or 0)

    total_visitors = await scalar(select(visitors))
    visitors_today = await scalar(
        select(visitors).where(_local_day() == cast(func.timezone(REPORT_TIMEZONE, func.now()), Date))
    )
    visitors_7d = await scalar(
        select(visitors).where(AnalyticsEvent.created_at >= now - timedelta(days=7))
    )
    pageviews = await scalar(select(func.count(AnalyticsEvent.id)).where(is_pageview))

    # Returning = seen on at least two different calendar days.
    per_visitor_days = (
        select(AnalyticsEvent.visitor_id)
        .group_by(AnalyticsEvent.visitor_id)
        .having(func.count(distinct(_local_day())) >= 2)
        .subquery()
    )
    returning_visitors = await scalar(select(func.count()).select_from(per_visitor_days))

    day = _local_day().label("day")
    daily_rows = (
        await db.execute(
            select(day, visitors, func.count(AnalyticsEvent.id).filter(is_pageview))
            .where(AnalyticsEvent.created_at >= since)
            .group_by(day)
            .order_by(day)
        )
    ).all()

    page_rows = (
        await db.execute(
            select(AnalyticsEvent.path, func.count(AnalyticsEvent.id), visitors)
            .where(is_pageview, AnalyticsEvent.created_at >= since)
            .group_by(AnalyticsEvent.path)
            .order_by(func.count(AnalyticsEvent.id).desc())
            .limit(TOP_LIMIT)
        )
    ).all()

    search_label = func.lower(AnalyticsEvent.label)
    search_rows = (
        await db.execute(
            select(search_label, func.count(AnalyticsEvent.id))
            .where(
                AnalyticsEvent.event == "search",
                AnalyticsEvent.label.isnot(None),
                AnalyticsEvent.created_at >= since,
            )
            .group_by(search_label)
            .order_by(func.count(AnalyticsEvent.id).desc())
            .limit(TOP_LIMIT)
        )
    ).all()

    event_rows = (
        await db.execute(
            select(AnalyticsEvent.event, func.count(AnalyticsEvent.id))
            .where(AnalyticsEvent.created_at >= since)
            .group_by(AnalyticsEvent.event)
        )
    ).all()

    return AudienceStats(
        days=days,
        total_visitors=total_visitors,
        visitors_today=visitors_today,
        visitors_7d=visitors_7d,
        returning_visitors=returning_visitors,
        pageviews=pageviews,
        daily=[
            DailyAudience(date=r[0].isoformat(), visitors=int(r[1]), pageviews=int(r[2] or 0))
            for r in daily_rows
        ],
        top_pages=[PageStat(path=r[0], views=int(r[1]), visitors=int(r[2])) for r in page_rows],
        top_searches=[EventCount(label=r[0], count=int(r[1])) for r in search_rows],
        events={r[0]: int(r[1]) for r in event_rows},
    )
