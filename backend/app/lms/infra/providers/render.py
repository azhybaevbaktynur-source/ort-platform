"""Render (API): the service, its last deploy (INFRA_PANEL_DESIGN 2) and the bandwidth this calendar month
(USAGE_MONITORING_DESIGN 2). Three GETs per refresh. A failed bandwidth call keeps the service data (`partial`).

The bandwidth answer is `[{labels, values: [{timestamp, value}], unit}]`; the API spec does not fix the unit (`GB` in its
example), so each series is converted by its own `unit` (decimal B / KB / MB / GB) and any other unit is
`bad_response`. Instance hours and build minutes are not in the API: the card shows their limits as not measured."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx

from app.core.config import settings
from app.lms.core import clock
from app.lms.infra.providers import ProviderError, midnight, obj, opt_float, opt_str, request_json

NAME = "render"
API = "https://api.render.com/v1"
FAILED_DEPLOYS = ("build_failed", "update_failed", "pre_deploy_failed", "canceled", "deactivated")
# https://render.com/pricing, https://render.com/docs/free (2026-12-05)
HOBBY_BANDWIDTH_BYTES = 5_000_000_000  # 5 GB per month on the Hobby workspace
FREE_INSTANCE_HOURS = 750  # per month, Free instances
BUILD_MINUTES = 500  # pipeline minutes per month, Hobby
BANDWIDTH_UNITS = {"B": 1, "KB": 1_000, "MB": 1_000_000, "GB": 1_000_000_000}


@dataclass(frozen=True)
class RenderService:
    plan: Optional[str]
    region: Optional[str]
    suspended: bool
    auto_deploy: Optional[str]
    url: Optional[str]
    deploy_status: Optional[str]
    deploy_commit: Optional[str]  # first 7 characters, as /health shows it
    deploy_message: Optional[str]  # first line, 120 characters
    deploy_finished_at: Optional[str]
    bandwidth_bytes: Optional[int]  # this calendar month; None when the call failed
    bandwidth_error: Optional[str]  # the fixed error code of a failed bandwidth call
    partial: bool


def connection() -> str:
    return "connected" if settings.RENDER_API_KEY and settings.RENDER_SERVICE_ID else "not_connected"


def dashboard_url() -> str:
    sid = settings.RENDER_SERVICE_ID
    return f"https://dashboard.render.com/web/{sid}" if sid else "https://dashboard.render.com/"


def _z(dt) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def bandwidth(client: httpx.Client, headers: dict) -> int:
    """Bytes served this calendar month (Σ of every series)."""
    now = clock.now()
    body = request_json(client, "GET", f"{API}/metrics/bandwidth", headers=headers,
                        params={"resource": settings.RENDER_SERVICE_ID,
                                "startTime": _z(midnight(now.date().replace(day=1))), "endTime": _z(now)})
    if not isinstance(body, list):
        raise ProviderError("bad_response")
    total = 0.0
    for series in body:
        series = obj(series)
        values = series.get("values")
        if not isinstance(values, list):
            raise ProviderError("bad_response")
        if not values:
            continue
        unit = series.get("unit")
        factor = BANDWIDTH_UNITS.get(unit.upper()) if isinstance(unit, str) else None
        if factor is None:
            raise ProviderError("bad_response")
        for v in values:
            total += (opt_float(obj(v).get("value")) or 0.0) * factor
    return int(round(total))


def fetch(client: httpx.Client) -> RenderService:
    headers = {"Authorization": f"Bearer {settings.RENDER_API_KEY}", "Accept": "application/json"}
    base = f"{API}/services/{settings.RENDER_SERVICE_ID}"
    svc = obj(request_json(client, "GET", base, headers=headers))
    details = svc.get("serviceDetails") if isinstance(svc.get("serviceDetails"), dict) else {}
    deploys = request_json(client, "GET", f"{base}/deploys", headers=headers, params={"limit": 1})
    if not isinstance(deploys, list):
        raise ProviderError("bad_response")
    deploy: dict = {}
    if deploys:
        first = obj(deploys[0])
        deploy = obj(first.get("deploy", first))
    commit = deploy.get("commit") if isinstance(deploy.get("commit"), dict) else {}
    message = opt_str(commit.get("message"), 2000)
    suspended = svc.get("suspended")
    try:
        bw, bw_error = bandwidth(client, headers), None
    except ProviderError as e:  # e.g. a key without Monitoring: Read; the service data stays
        bw, bw_error = None, e.code
    return RenderService(
        plan=opt_str(details.get("plan")),
        region=opt_str(details.get("region")),
        suspended=isinstance(suspended, str) and suspended != "not_suspended",
        auto_deploy=opt_str(svc.get("autoDeployTrigger", svc.get("autoDeploy"))),
        url=opt_str(details.get("url"), 200),
        deploy_status=opt_str(deploy.get("status")),
        deploy_commit=(opt_str(commit.get("id")) or "")[:7] or None,
        deploy_message=message.splitlines()[0][:120] if message else None,
        deploy_finished_at=opt_str(deploy.get("finishedAt")),
        bandwidth_bytes=bw,
        bandwidth_error=bw_error,
        partial=bw_error is not None,
    )
