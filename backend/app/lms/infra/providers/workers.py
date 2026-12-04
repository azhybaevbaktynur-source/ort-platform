"""Cloudflare Workers (the frontend, `ort-web`): requests, errors and CPU time this billing period from the GraphQL
Analytics API (USAGE_MONITORING_DESIGN 2). One POST per refresh; the token is the R2 card's (Account Analytics Read).

Workers Paid includes 10 M requests and 30 M CPU-ms per month, reset on the subscription day (`WORKERS_BILLING_DAY`).

CPU time: the Cloudflare tutorial documents only `quantiles { cpuTimeP50 cpuTimeP99 }`; a `sum { cpuTimeUs }` field is
reported by a third-party schema mirror only. `CPU_SOURCE` picks the path:
- "sum": Σ `sum.cpuTimeUs` / 1000 (exact). TO BE CONFIRMED on the first live call (or by the introspection query
  `__type(name: "AccountWorkersInvocationsAdaptiveSum") { fields { name } }`): if the API answers a GraphQL error (the
  card shows `graphql_error`), switch to "p50".
- "p50": Σ (requests × `quantiles.cpuTimeP50`) / 1000 per day, flagged `cpu_estimated` (the card shows "≈")."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx

from app.core.config import settings
from app.lms.core import clock
from app.lms.infra.providers import ProviderError, billing_period, midnight, obj, opt_float, opt_int, request_json
from app.lms.infra.providers.cloudflare import GRAPHQL, account_id

NAME = "workers"
INCLUDED_REQUESTS = 10_000_000  # Workers Paid, per month (https://developers.cloudflare.com/workers/platform/pricing/)
INCLUDED_CPU_MS = 30_000_000
CPU_SOURCE = "sum"  # "sum" | "p50", see the module docstring


def query(cpu_source: str) -> str:
    sums = "requests errors cpuTimeUs" if cpu_source == "sum" else "requests errors"
    quantiles = "" if cpu_source == "sum" else "\n        quantiles { cpuTimeP50 }"
    return f"""query WorkersUsage($accountTag: string!, $script: string!, $start: Time!, $end: Time!) {{
  viewer {{
    accounts(filter: {{accountTag: $accountTag}}) {{
      invocations: workersInvocationsAdaptive(limit: 10000, filter: {{scriptName: $script, datetime_geq: $start,
                                               datetime_leq: $end}}) {{
        sum {{ {sums} }}{quantiles}
        dimensions {{ date }}
      }}
    }}
  }}
}}"""


@dataclass(frozen=True)
class WorkersUsage:
    script: str
    period_start: str  # ISO date, the billing period's first day
    period_end: str  # ISO date, the reset day
    requests: int
    errors: int
    cpu_ms: Optional[int]
    cpu_estimated: bool
    days: int  # day groups in the answer


def script_name() -> str:
    return settings.CLOUDFLARE_WORKER_NAME


def connection() -> str:
    return "connected" if settings.CLOUDFLARE_API_TOKEN and account_id() and script_name() else "not_connected"


def dashboard_url() -> str:
    acct = account_id()
    if not acct:
        return "https://dash.cloudflare.com/"
    return f"https://dash.cloudflare.com/{acct}/workers/services/view/{script_name()}"


def fetch(client: httpx.Client) -> WorkersUsage:
    now = clock.now()
    start, reset = billing_period(now.date(), settings.WORKERS_BILLING_DAY)
    cpu_source = CPU_SOURCE
    headers = {"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}", "Content-Type": "application/json"}
    variables = {"accountTag": account_id(), "script": script_name(),
                 "start": midnight(start).isoformat().replace("+00:00", "Z"),
                 "end": now.isoformat().replace("+00:00", "Z")}
    body = obj(request_json(client, "POST", GRAPHQL, headers=headers,
                            json={"query": query(cpu_source), "variables": variables}))
    if body.get("errors"):
        raise ProviderError("graphql_error")
    accounts = obj(obj(body.get("data")).get("viewer")).get("accounts")
    if not isinstance(accounts, list) or len(accounts) != 1:
        raise ProviderError("bad_response")
    rows = obj(accounts[0]).get("invocations")
    if not isinstance(rows, list):
        raise ProviderError("bad_response")
    requests = errors = 0
    cpu_us = 0.0
    for g in rows:
        g = obj(g)
        s = obj(g.get("sum"))
        n = opt_int(s.get("requests")) or 0
        requests += n
        errors += opt_int(s.get("errors")) or 0
        if cpu_source == "sum":
            cpu_us += opt_float(s.get("cpuTimeUs")) or 0.0
        else:
            cpu_us += n * (opt_float(obj(g.get("quantiles")).get("cpuTimeP50")) or 0.0)
    return WorkersUsage(script=script_name()[:64], period_start=start.isoformat(), period_end=reset.isoformat(),
                        requests=requests, errors=errors, cpu_ms=int(round(cpu_us / 1000)),
                        cpu_estimated=cpu_source != "sum", days=len(rows))
