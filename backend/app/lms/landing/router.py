"""D5 beacon (docs/phases/LANDING_DESIGN.md §6): `POST /public/visit` from the landing page, no auth, no cookies.

Body `{kind: "landing_view", lang: "en"|"ky"|"ru"}` (nothing else is accepted). Counts one visit for today and that
language; rate-limited per client address (429 `rate_limited`, nothing counted). The answer carries the lowest Pro
price the owner has set (`pro_from_kgs`, null while unset), so the static page needs no second request."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.lms.core.deps import client_ip_hash
from app.lms.landing import service

LANDING_POLICIES: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/public/visit"): "public+ratelimit",  # per client address; stores day, kind and language only
}

router = APIRouter(prefix="/public", tags=["Public"])


class VisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["landing_view"]
    lang: Literal["en", "ky", "ru"]


class VisitOut(BaseModel):
    pro_from_kgs: Optional[int] = None


@router.post("/visit", response_model=VisitOut)
def landing_visit(body: VisitIn, request: Request, db: Session = Depends(get_db)) -> VisitOut:
    service.visit(db, body.lang, client_ip_hash(request))
    return VisitOut(pro_from_kgs=service.pro_from_kgs(db))
