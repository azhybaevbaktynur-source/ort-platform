"""Monthly cost estimate (INFRA_PANEL_DESIGN 4, D-I5-5): static rows mirroring the table in `docs/COSTS.md`.

`service` is the first column of that table, word for word: `tests/lms/test_infra.py` fails when a row here and a row
there stop matching. Change both together. A row is `verified=True` only when its prices were read on the provider's
pricing page on `AS_OF` (USAGE_MONITORING_DESIGN 10); every other "next plan" price is unverified (COSTS.md says so)."""
from __future__ import annotations

from typing import NamedTuple, Optional

SOURCE = "docs/COSTS.md"
AS_OF = "2026-12-05"
# Neon Launch storage (DB_STORAGE_REVIEW 3, plan pages read 2026-11-12); the Services panel's upgrade hint shows it.
# The only place this price lives in code.
NEON_LAUNCH_STORAGE_USD_PER_GB_MONTH = 0.35


class CostRow(NamedTuple):
    key: str  # i18n key under infra.costs.*
    service: str  # first column of docs/COSTS.md
    plan: str
    usd_per_month: Optional[float]  # current plan; None = unknown
    next_plan: Optional[str]
    next_usd_per_month: Optional[float]  # None = usage-based or unknown
    next_unit: Optional[str]  # "month", "seat", "usage"
    verified: bool = False


COST_ROWS: tuple[CostRow, ...] = (
    CostRow("render", "Render (API)", "Free", 0, "Starter", 7, "month"),
    CostRow("neon", "Neon (database)", "Free", 0, "Launch", None, "usage"),
    # $5 minimum, 10 M requests + 30 M CPU-ms included, then $0.30/M requests and $0.02/M CPU-ms (USAGE_MONITORING 10)
    CostRow("workers", "Cloudflare Workers (frontend)", "Paid", 5, None, None, "usage", verified=True),
    CostRow("vercel", "Vercel (frontend)", "Hobby (rollback until 2026-12-18)", 0, "Pro", 20, "seat"),
    CostRow("r2", "Cloudflare R2", "Free tier", 0, None, None, "usage"),
    # 10 GB free, egress free up to 3x storage, Class A/B/C transactions free
    CostRow("b2", "Backblaze B2 (backups)", "Free tier", 0, None, None, "usage", verified=True),
    CostRow("email", "Resend / Brevo / SMTP (email)", "Free", 0, None, None, None),
    CostRow("github", "GitHub (CI, uptime)", "Free", 0, None, None, None),
    CostRow("sentry", "Sentry", "Developer", 0, "Team", 29, "month", verified=True),  # SENTRY_DSN set since 2026-12-03
)


def summary() -> dict:
    known = [r.usd_per_month for r in COST_ROWS if r.usd_per_month is not None]
    return {
        "total_usd": float(sum(known)),
        "complete": len(known) == len(COST_ROWS),
        "rows": [r._asdict() for r in COST_ROWS],
        "source": SOURCE,
        "as_of": AS_OF,
    }
