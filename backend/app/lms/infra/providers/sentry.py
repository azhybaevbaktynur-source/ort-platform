"""Sentry: accepted errors this billing period from `stats_v2` (USAGE_MONITORING_DESIGN 2). One GET per refresh with an
internal integration token (`org:read`). The Developer plan includes 5,000 errors per month; the billing day is not in
the API (`SENTRY_BILLING_DAY`, default 1). With `SENTRY_DSN` empty the app sends nothing: the card is `unavailable`."""
from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.lms.core import clock
from app.lms.infra.providers import ProviderError, billing_period, midnight, obj, opt_int, request_json

NAME = "sentry"
PLAN = "developer"  # the API does not return the plan; the limit below is the Developer plan's
INCLUDED_ERRORS = 5_000  # https://sentry.io/pricing/ (2026-12-05)
TOTAL = "sum(quantity)"


@dataclass(frozen=True)
class SentryUsage:
    errors_month: int
    period_start: str  # ISO date
    period_end: str  # ISO date, the reset day


def connection() -> str:
    if not settings.SENTRY_DSN:
        return "unavailable"
    return "connected" if settings.SENTRY_API_TOKEN and settings.SENTRY_ORG_SLUG else "not_connected"


def dashboard_url() -> str:
    org = settings.SENTRY_ORG_SLUG
    return f"https://{org}.sentry.io/settings/billing/" if org else "https://sentry.io/"


def fetch(client: httpx.Client) -> SentryUsage:
    now = clock.now()
    start, reset = billing_period(now.date(), settings.SENTRY_BILLING_DAY)
    headers = {"Authorization": f"Bearer {settings.SENTRY_API_TOKEN}", "Accept": "application/json"}
    url = f"{settings.SENTRY_API_BASE.rstrip('/')}/api/0/organizations/{settings.SENTRY_ORG_SLUG}/stats_v2/"
    params = [("field", TOTAL), ("groupBy", "category"), ("groupBy", "outcome"), ("category", "error"),
              ("outcome", "accepted"), ("interval", "1d"),
              ("start", midnight(start).isoformat().replace("+00:00", "Z")),
              ("end", now.isoformat().replace("+00:00", "Z"))]
    body = obj(request_json(client, "GET", url, headers=headers, params=params))
    groups = body.get("groups")
    if not isinstance(groups, list):
        raise ProviderError("bad_response")
    total = 0
    for g in groups:
        g = obj(g)
        by = g.get("by") if isinstance(g.get("by"), dict) else {}
        if by.get("outcome", "accepted") != "accepted" or by.get("category", "error") != "error":
            continue
        total += opt_int(obj(g.get("totals")).get(TOTAL)) or 0
    return SentryUsage(errors_month=total, period_start=start.isoformat(), period_end=reset.isoformat())
