"""Finik QR payments: checkout, the webhook, the status a student polls (docs/designs/finik-payments.md).

Security rules (the design's §3):
- The price is the owner's setting at checkout, copied into the row; a plan without a price cannot be bought (no
  default prices in code). The QR carries that fixed amount and the webhook must report exactly it.
- Pro is only ever an `access_passes` chain: a paid payment adds one pass (`source='payment'`), in one transaction with
  the payment row and the audit event, under the user row lock (lock order of S3 §7.2: user, then payment).
- The webhook is trusted only after `finik.verify_webhook` (Finik's RSA signature over our own host and path, a fresh
  timestamp, a size cap). Finik's webhook key is shared by all its merchants, so a signature alone does not prove the
  money is ours: `data.accountId` must be present and equal to ours (security review 2026-12-18, HIGH-1). A signed
  "paid" that fails a money check (amount, account, older than 24 h, a season that ended, a deleted account) grants
  nothing: the row goes to `review` for the platform admin. Replays are answered 200 and change nothing.
- Who may pay: the rollout switch `access.rollout.PAYMENTS` (kill switch `LMS_PAYMENTS=off`), never a test student;
  checkout is rate limited (10 an hour per person).
- Nothing about the payer is stored or logged: no card, phone or name; secrets never leave `finik.py`."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Mapping, Optional

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.lms.access import rollout
from app.lms.access import service as access
from app.lms.attempts.timing import as_utc
from app.lms.audit import service as audit
from app.lms.core import clock, ratelimit
from app.lms.core.errors import LMSError, NotFound, RateLimited, ValidationFailed
from app.lms.payments import finik
from app.lms.payments.models import Payment
from app.models.user import User

log = logging.getLogger(__name__)

CHECKOUT_USER_1H = ratelimit.Limit("pay_checkout_user_1h", 10, 3600)
PAYABLE_FOR = timedelta(hours=24)  # a QR paid later than this goes to review (the price may have changed since)
WEBHOOK_IP_1H = ratelimit.Limit("pay_webhook_ip_1h", 600, 3600, is_ip_rule=True)
LANGS = ("ru", "ky", "en")
AUDIT_PAID = "access.payment"
AUDIT_REVIEW = "access.payment_review"


class PaymentUnavailable(LMSError):
    status_code = 403
    code = "payment_unavailable"


class PaymentProviderError(LMSError):
    status_code = 502
    code = "payment_provider_error"


class WebhookRejected(LMSError):
    status_code = 401
    code = "invalid_signature"


def pay_online(db: Session, user: User) -> bool:
    """«Оплатить» is shown to this person: Finik is configured, the rollout switch lets them in, not a test student."""
    if getattr(user, "is_test_student", False) or rollout.env_mode(rollout.PAYMENTS) == "off":
        return False
    return finik.config() is not None and rollout.enabled(db, rollout.PAYMENTS, user.id)


def _description(plan: dict) -> str:
    if plan["days"]:
        return f"BilimSpace Pro, {plan['days']} days"
    return f"BilimSpace Pro, until {plan['season_end'].isoformat()}"


def checkout(db: Session, user: User, plan_id: str, lang: str, *, request: Optional[Request] = None) -> dict:
    """A pending payment for `plan_id` at the owner's current price and Finik's QR page for it."""
    db.rollback()  # end the read transaction before the limiter (SQLite)
    allowed, retry = ratelimit.hit_all([(f"pay_checkout:{user.id}", CHECKOUT_USER_1H)])
    if not allowed:
        raise RateLimited("Too many requests", details={"retry_after_seconds": retry})
    cfg = finik.config()
    if cfg is None or not pay_online(db, user):
        raise PaymentUnavailable("Online payment is not available")
    if lang not in LANGS:
        raise ValidationFailed("Unknown language", code="lang_invalid")
    now = clock.now()
    plan = next((p for p in access.offer(db, user.id, now=now)["plans"] if p["id"] == plan_id), None)
    if plan is None:
        raise ValidationFailed("This plan cannot be bought now", code="plan_unavailable")
    price = plan["price_kgs"]
    if not isinstance(price, int) or price <= 0:
        raise ValidationFailed("This plan has no price", code="plan_price_not_set")
    if plan["new_ends_at"] > now + timedelta(days=access.MAX_GRANT_DAYS):
        raise ValidationFailed("Pro would last more than 400 days", code="pro_too_long")
    payment = Payment(id=uuid.uuid4(), user_id=user.id, plan=plan_id, amount_kgs=price, status="created",
                      created_at=now)
    db.add(payment)
    db.commit()
    front = settings.FRONTEND_URL.rstrip("/")
    try:
        url = finik.create_payment(cfg, payment_id=str(payment.id), amount_kgs=price, description=_description(plan),
                                   redirect_url=f"{front}/{lang}/pro/payment?id={payment.id}", lang=lang)
    except finik.FinikError as exc:
        payment.status = "failed"
        db.commit()
        log.warning("finik checkout failed: payment=%s %s", payment.id, exc)
        raise PaymentProviderError("Could not start the payment") from None
    payment.status = "pending"
    db.commit()
    log.info("finik checkout: payment=%s plan=%s amount=%s", payment.id, plan_id, price)
    return {"payment_id": payment.id, "checkout_url": url}


def _payment_id(body: dict) -> Optional[uuid.UUID]:
    """Our PaymentId as Finik echoes it: `fields.paymentId` (Web SDK webhook), else `transactionId` (equal to it in
    Finik's real example)."""
    fields = body.get("fields")
    for raw in ((fields or {}).get("paymentId") if isinstance(fields, dict) else None, body.get("transactionId")):
        if isinstance(raw, str):
            try:
                return uuid.UUID(raw.strip())
            except ValueError:
                continue
    return None


def _whole(value: Any) -> Optional[int]:
    """A whole number of som from the JSON (100 or 100.0), else None (a bool, a string, 99.5)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if float(value).is_integer() else None


def _short(value: Any, n: int) -> Optional[str]:
    return str(value)[:n] if isinstance(value, (str, int)) and str(value) else None


def webhook(db: Session, *, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes,
            ip_hash: Optional[str], request: Optional[Request] = None) -> dict:
    """Finik's webhook (sent only for a successful payment, at least once, retried until 200)."""
    if ip_hash:
        allowed, retry = ratelimit.hit_all([(f"pay_webhook:ip:{ip_hash}", WEBHOOK_IP_1H)])
        if not allowed:
            raise RateLimited("Too many requests", details={"retry_after_seconds": retry})
    cfg = finik.config()
    body = finik.verify_webhook(cfg, headers=headers, query=query, raw_body=raw_body) if cfg else None
    if body is None:
        log.warning("finik webhook rejected (signature, timestamp, size or configuration)")
        raise WebhookRejected("Invalid webhook signature")
    if str(body.get("status") or "").strip().lower() != "succeeded":
        return {"ok": True, "result": "ignored"}
    pid = _payment_id(body)
    owner = db.execute(select(Payment.user_id).where(Payment.id == pid)).scalar_one_or_none() if pid else None
    if owner is None:
        log.warning("finik webhook for an unknown payment: %s", pid)
        return {"ok": True, "result": "unknown"}
    now = clock.now()
    user = access._lock_user(db, owner)  # S3 §7.2 lock order: the user row, then the payment row
    payment = db.execute(select(Payment).where(Payment.id == pid).with_for_update()
                         .execution_options(populate_existing=True)).scalar_one()
    if payment.status in ("paid", "review"):
        db.rollback()
        return {"ok": True, "result": "duplicate"}
    tx_id = _short(body.get("transactionId"), 128) or str(payment.id)
    reused = db.execute(select(Payment.id).where(Payment.provider == payment.provider, Payment.provider_tx_id == tx_id,
                                                 Payment.id != payment.id)).first()
    if reused is not None:  # one Finik transaction settles one payment
        db.rollback()
        log.error("finik webhook: transaction id already settled another payment: payment=%s", pid)
        return {"ok": True, "result": "duplicate"}
    payment.provider_tx_id = tx_id
    payment.provider_op_id = _short(body.get("id"), 160)
    data = body.get("data")
    account = data.get("accountId") if isinstance(data, dict) else None
    reason = None
    if _whole(body.get("amount")) != payment.amount_kgs:
        reason = "amount"
    elif account != cfg.account_id:  # absent counts as foreign: another merchant's QR echoing our PaymentId
        reason = "account"
    elif user is None or user.deleted_at is not None:
        reason = "user_deleted"
    elif now - as_utc(payment.created_at) > PAYABLE_FOR:
        reason = "stale"
    # a `failed` row stays payable: our call may have timed out after Finik had created the QR
    p = None
    if reason is None:
        p = access.grant_for_payment(db, user.id, payment.plan, now=now)
        if p is None:
            reason = "season_ended"
    details = {"payment_id": str(payment.id), "plan": payment.plan, "amount_kgs": payment.amount_kgs}
    if reason:
        payment.status, payment.review_reason = "review", reason
        if user is not None:
            audit.record(db, actor=user, action=AUDIT_REVIEW, target_type="user", target_id=user.id,
                         details=details | {"review_reason": reason, "reported_amount": _whole(body.get("amount"))},
                         request=request)
        result = "review"
        log.error("finik payment needs review: payment=%s reason=%s", payment.id, reason)
    else:
        db.flush()  # the pass row exists before the payment points at it (no ORM relationship orders the two)
        payment.status, payment.pass_id, payment.paid_at = "paid", p.id, now
        audit.record(db, actor=user, action=AUDIT_PAID, target_type="access_pass", target_id=str(p.id),
                     details=details | {"pass_id": str(p.id), "ends_at": p.ends_at.isoformat()}, request=request)
        result = "paid"
        log.info("finik payment paid: payment=%s pass=%s", payment.id, p.id)
    try:
        db.commit()
    except IntegrityError:  # only a concurrent webhook for the same Finik transaction can get here
        db.rollback()
        log.exception("finik webhook: integrity error, nothing changed: payment=%s", pid)
        return {"ok": True, "result": "duplicate"}
    return {"ok": True, "result": result}


def status(db: Session, user: User, payment_id: uuid.UUID) -> dict:
    """The caller's own payment (404 for anyone else's) and their Pro status now."""
    payment = db.execute(select(Payment).where(Payment.id == payment_id, Payment.user_id == user.id)).scalar_one_or_none()
    if payment is None:
        raise NotFound("Payment not found", code="payment_not_found")
    now = clock.now()
    return {"id": payment.id, "plan": payment.plan, "amount_kgs": payment.amount_kgs,
            "status": "pending" if payment.status == "created" else payment.status,
            "created_at": payment.created_at, "paid_at": payment.paid_at, "access": access.status(db, user.id, now=now)}


__all__ = ["pay_online", "checkout", "webhook", "status", "PaymentUnavailable", "PaymentProviderError",
           "WebhookRejected", "AUDIT_PAID", "AUDIT_REVIEW", "CHECKOUT_USER_1H"]
