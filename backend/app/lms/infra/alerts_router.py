"""`POST /internal/infra/alerts?dry_run=0|1` (USAGE_MONITORING_DESIGN 5): the 2-hourly GitHub workflow
(`.github/workflows/usage-alerts.yml`). `X-Sweep-Token` = `ATTEMPT_SWEEP_TOKEN`, the same 404 as `/internal/maintenance`
(the route does not reveal that it exists). Refreshes the stale snapshots (TTL honoured), reads the panel and mails the
new alerts (`alerts.check`). A token run has no actor, so nothing is audited (as maintenance)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.core.errors import ValidationFailed
from app.lms.infra import alerts, service
from app.lms.maintenance.router import _check_token

router = APIRouter()

INFRA_ALERT_POLICIES: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/internal/infra/alerts"): "internal_token",
}


class SentOut(BaseModel):
    metric_key: str
    level: str


class AlertRunOut(BaseModel):
    checked_at: datetime
    dry_run: bool
    candidates: int
    sent: list[SentOut]
    deduplicated: int
    recipients: int
    errors: list[str]


@router.post("/infra/alerts", response_model=AlertRunOut)
def run_alerts(dry_run: Optional[str] = Query(None), x_sweep_token: Optional[str] = Header(None),
               db: Session = Depends(get_db)):
    """The token is checked before anything else, so a wrong token never learns more than 404. Sends unless
    `dry_run=1`."""
    _check_token(x_sweep_token)
    if dry_run not in (None, "0", "1"):
        raise ValidationFailed("dry_run must be 0 or 1")
    service.refresh(db)
    out = service.read(db)
    return alerts.check(db, out, dry_run=dry_run == "1")
