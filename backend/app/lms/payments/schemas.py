"""Finik QR payments API shapes (docs/designs/finik-payments.md)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

from app.lms.access.schemas import OfferStatusOut


class CheckoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: Literal["month_1", "month_3", "season"]
    lang: Literal["ru", "ky", "en"] = "ru"


class CheckoutOut(BaseModel):
    payment_id: uuid.UUID
    checkout_url: str


class PaymentOut(BaseModel):
    id: uuid.UUID
    plan: str
    amount_kgs: int
    status: Literal["pending", "paid", "failed", "review"]
    created_at: datetime
    paid_at: Optional[datetime] = None
    access: OfferStatusOut  # the caller's Pro now (the page shows the new end date once paid)
