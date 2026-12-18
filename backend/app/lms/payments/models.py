"""Finik QR payments (migration 0046_payments; docs/designs/finik-payments.md).

One row per checkout. `status`:
- `created`: the row exists, Finik was not asked yet (a crash between the two leaves it here; harmless);
- `pending`: Finik gave a QR page; the student may pay;
- `paid`: Finik's signed webhook arrived with the right amount: the pass (`pass_id`) is granted;
- `failed`: Finik refused to create the payment (nothing was charged);
- `review`: a signed webhook said "paid" but something does not match (amount, our account, a deleted account): no
  pass is granted and the platform admin checks it in Finik's cabinet (audit `access.payment_review`); reasons:
  amount, account (missing or not ours), user_deleted, stale (paid over 24 h after checkout), season_ended.

The price is copied at checkout (`amount_kgs`) and the webhook must report exactly that amount. The row is a revenue
record: it stays (pointing at the tombstone) when the account is deleted, like `access_passes`. Nothing about the payer
is stored (no card, phone or name); Finik's ids only."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.lms.core.models import UUIDPKMixin, utcnow

STATUSES = ("created", "pending", "paid", "failed", "review")
PROVIDERS = ("finik",)


class Payment(UUIDPKMixin, Base):
    __tablename__ = "payments"

    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False, default="finik", server_default="finik")
    plan: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_kgs: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="created", server_default="created")
    # Finik's `transactionId` from the webhook (idempotency); its operation `id` alongside, for the cabinet
    provider_tx_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    provider_op_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    pass_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("access_passes.id", ondelete="RESTRICT"), nullable=True)
    review_reason: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # see the module docstring
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('created','pending','paid','failed','review')", name="status_valid"),
        CheckConstraint("provider IN ('finik')", name="provider_valid"),
        CheckConstraint("plan IN ('month_1','month_3','season')", name="plan_valid"),
        CheckConstraint("amount_kgs > 0", name="amount_positive"),
        CheckConstraint("status <> 'paid' OR (pass_id IS NOT NULL AND paid_at IS NOT NULL)", name="paid_has_pass"),
        UniqueConstraint("provider", "provider_tx_id"),  # uq_payments_provider (naming convention)
        UniqueConstraint("pass_id"),
        Index("ix_payments_user_id_created_at", "user_id", "created_at"),
        Index("ix_payments_status_created_at", "status", "created_at"),
    )
