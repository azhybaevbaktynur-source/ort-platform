"""Finik QR payments routes (docs/designs/finik-payments.md).

- `POST /me/pro/checkout {plan, lang}`: authenticated, 10 an hour per person; a pending payment and Finik's QR page.
- `GET /me/pro/payments/{payment_id}`: authenticated, own payments only (404 otherwise).
- `POST /webhooks/finik`: public; trusted only with Finik's RSA signature (the address is `FINIK_WEBHOOK_URL`, already
  set on Render); per-network limit 600 an hour.
- `GET/PUT /admin/features/payments`: platform admin; the rollout switch for «Оплатить» (audited)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.access import rollout
from app.lms.core.deps import client_ip_hash, get_lms_user, require_platform_admin
from app.lms.payments import finik
from app.lms.payments import schemas as sch
from app.lms.payments import service
from app.models.user import User

me_router = APIRouter()
webhook_router = APIRouter()
admin_router = APIRouter()
AUDIT_FLAG = "features.payments_update"

_V = "/api/v1"
PAYMENT_POLICIES: dict[tuple[str, str], str] = {
    ("POST", f"{_V}/me/pro/checkout"): "authenticated+ratelimit",
    ("GET", f"{_V}/me/pro/payments/{{payment_id}}"): "authenticated",
    ("POST", f"{_V}/webhooks/finik"): "public+ratelimit",  # + Finik's RSA signature, checked before anything else
    ("GET", f"{_V}/admin/features/payments"): "platform_admin",
    ("PUT", f"{_V}/admin/features/payments"): "platform_admin",
}


@me_router.post("/pro/checkout", response_model=sch.CheckoutOut)
def checkout(body: sch.CheckoutIn, request: Request, user: User = Depends(get_lms_user), db: Session = Depends(get_db)):
    return service.checkout(db, user, body.plan, body.lang, request=request)


@me_router.get("/pro/payments/{payment_id}", response_model=sch.PaymentOut)
def payment(payment_id: uuid.UUID, user: User = Depends(get_lms_user), db: Session = Depends(get_db)):
    return service.status(db, user, payment_id)


async def _capped_body(request: Request) -> bytes:
    """The body, but never more than `WEBHOOK_MAX_BYTES + 1` bytes in memory (a longer one is refused as unsigned)."""
    declared = request.headers.get("content-length", "")
    if declared and (not finik.digits(declared, 12) or int(declared) > finik.WEBHOOK_MAX_BYTES):
        return b"x" * (finik.WEBHOOK_MAX_BYTES + 1)
    buf = bytearray()
    async for chunk in request.stream():
        buf += chunk
        if len(buf) > finik.WEBHOOK_MAX_BYTES:
            break
    return bytes(buf)


@webhook_router.post("/finik")
async def finik_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await _capped_body(request)
    # the database work runs off the event loop (the rest of the API is sync routes)
    return await run_in_threadpool(service.webhook, db, headers=dict(request.headers),
                                   query=dict(request.query_params), raw_body=raw,
                                   ip_hash=client_ip_hash(request), request=request)


@admin_router.get("/features/payments", response_model=rollout.FlagOut)
def read_flag(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return rollout.flag_out(db, rollout.PAYMENTS)


@admin_router.put("/features/payments", response_model=rollout.FlagOut)
def write_flag(data: rollout.FlagIn, request: Request, admin: User = Depends(require_platform_admin),
               db: Session = Depends(get_db)):
    return rollout.write(db, admin, rollout.PAYMENTS, data, audit_action=AUDIT_FLAG, request=request)


__all__ = ["me_router", "webhook_router", "admin_router", "PAYMENT_POLICIES"]
