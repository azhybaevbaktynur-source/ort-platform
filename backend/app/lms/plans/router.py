"""Plan coverage (staff) and the diagnostic go-live gate (platform admin) (DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.11).

- `GET /courses/{course_id}/plan-coverage`: `course:content.read_admin` on the exam course (its teachers and
  assistants, platform admins); 404 for a course that is not an exam course. Counts and content ids only.
- `GET /admin/diagnostic-gate`, `PUT /admin/diagnostic-gate/{course_id} {owner_phone_ok}`: platform admin; the PUT is
  audited (`diagnostic.gate_update`)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext, get_authz
from app.db.session import get_db
from app.lms.core.deps import require_platform_admin
from app.lms.courses import service as course_svc
from app.lms.plans import coverage, gate
from app.lms.plans import schemas as sch
from app.models.user import User

router = APIRouter()
admin_router = APIRouter()

PLANS_POLICIES: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/courses/{course_id}/plan-coverage"): "course:content.read_admin",
    ("GET", "/api/v1/admin/diagnostic-gate"): "platform_admin",
    ("PUT", "/api/v1/admin/diagnostic-gate/{course_id}"): "platform_admin",  # audited diagnostic.gate_update
}


@router.get("/courses/{course_id}/plan-coverage", response_model=sch.PlanCoverageOut)
def plan_coverage(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    course = course_svc.load_course(ctx.db, course_id)
    course_svc.require_course(ctx, A.CONTENT_READ_ADMIN, course)
    return coverage.plan_coverage(ctx.db, course)


@admin_router.get("/diagnostic-gate", response_model=sch.DiagnosticGateOut)
def read_gate(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.read(db)


@admin_router.put("/diagnostic-gate/{course_id}", response_model=sch.GateCourseOut)
def write_gate(course_id: uuid.UUID, data: sch.DiagnosticGateIn, request: Request,
               admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.write(db, admin, course_id, data, request=request)


__all__ = ["router", "admin_router", "PLANS_POLICIES"]
