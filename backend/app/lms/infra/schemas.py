"""`InfraOut` (INFRA_PANEL_DESIGN 5, USAGE_MONITORING_DESIGN 4). Levels are computed server-side so every client agrees:
`ok` < 70 %, `warning` >= 70 %, `critical` >= 90 % of the limit (`cards.WARNING_PERCENT`, `cards.CRITICAL_PERCENT`); the
database (Neon storage and the capacity block) uses `notice` >= 50 %, `warning` >= 70 %, `critical` >= 85 % and the
exams-that-fit rule (`capacity.db_level`, DB_STORAGE_REVIEW 7)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

Level = Literal["ok", "notice", "warning", "critical"]
CardStatus = Literal["ok", "warning", "error", "not_connected", "unavailable", "refreshing"]
Number = Union[int, float]
Scalar = Union[int, float, bool, str, None]


class MetricOut(BaseModel):
    key: str
    value: Optional[Number] = None
    limit: Optional[Number] = None  # None: the provider publishes no limit
    unit: str  # bytes | cu_hours | count | requests | emails | seconds | ms | minutes | hours
    percent: Optional[float] = None
    level: Level = "ok"
    source: Optional[str] = None  # R2: "cloudflare" or "counter" (our own count)
    reset_at: Optional[datetime] = None  # when the included amount resets; None: not periodic
    period: Literal["month", "day", "none"] = "none"
    measured: bool = True  # False: the provider's API does not report usage; `value` and `percent` are None
    estimated: bool = False  # True: derived, not read (Workers CPU from the P50 fallback)


class FlagOut(BaseModel):
    key: str
    level: Level
    at: Optional[datetime] = None  # the date a flag is about (last backup, rollback end)


class CardOut(BaseModel):
    provider: str
    status: CardStatus
    plan: Optional[str] = None
    fetched_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    error_code: Optional[str] = None
    error_status: Optional[int] = None
    dashboard_url: Optional[str] = None
    metrics: list[MetricOut] = []
    flags: list[FlagOut] = []
    details: dict[str, Scalar] = {}


class CapacityOut(BaseModel):
    fits: int
    students: int
    exam_bytes: int
    used_bytes: int
    limit_bytes: int
    used_source: Literal["neon", "database", "database_estimate"]
    percent: Optional[float] = None
    level: Level = "ok"
    measured_at: Optional[datetime] = None
    estimated: bool
    history_seconds: Optional[int] = None
    branches: Optional[int] = None
    branches_limit: Optional[int] = None
    upgrade_storage_usd_per_gb_month: Optional[float] = None  # Neon Launch, from `costs.py`
    per_row_bytes: dict[str, int]


class CostRowOut(BaseModel):
    key: str
    service: str
    plan: str
    usd_per_month: Optional[float] = None
    next_plan: Optional[str] = None
    next_usd_per_month: Optional[float] = None
    next_unit: Optional[str] = None
    verified: bool


class CostsOut(BaseModel):
    total_usd: float
    complete: bool
    rows: list[CostRowOut]
    source: str
    as_of: str


class AlertSentOut(BaseModel):
    metric_key: str
    level: Level
    sent_at: datetime


class AlertThresholdsOut(BaseModel):
    warning: float = 70.0
    critical: float = 90.0


class AlertsOut(BaseModel):
    """USAGE_MONITORING_DESIGN 4, 5: read from `infra_alerts` (today, UTC) and `platform_settings`
    `infra.alerts_last_check`."""
    last_check_at: Optional[datetime] = None
    sent_today: list[AlertSentOut] = []
    thresholds: AlertThresholdsOut = Field(default_factory=AlertThresholdsOut)


class InfraOut(BaseModel):
    generated_at: datetime
    ttl_seconds: int
    cards: list[CardOut]
    capacity: CapacityOut
    costs: CostsOut
    alerts: AlertsOut = Field(default_factory=AlertsOut)
