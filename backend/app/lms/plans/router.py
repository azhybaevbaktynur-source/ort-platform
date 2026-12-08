"""Plan coverage (staff), the diagnostic go-live gate (platform admin) (DIAGNOSTIC_ONBOARDING_DESIGN C.3, C.11) and
the student's study plan (C.6, slice D3).

- `GET /courses/{course_id}/plan` (`?lang=` for the topic titles): the caller's own plan of an exam course. 404 while
  the diagnostic flag is off for the caller, then `course.read` from the DB (403 `not_enrolled`), then 404 for a
  course without a profile. NOTE: this GET may write: a missing or stale plan (`built_at` NULL after a debounced
  event) is built once (`service.ensure_fresh`), bounded by the student's own answers.
- `PUT /courses/{course_id}/plan {exam_date?, weekly_minutes?, overrides?}`: the same gate; validates and rebuilds.
- `GET /courses/{course_id}/people/{user_id}/plan`: staff of the exam course (`course:attempt.read_all`: its teachers
  and assistants) read a student's stored plan (no rebuild); 404 for a non-student.

- `GET /courses/{course_id}/plan-coverage`: `course:content.read_admin` on the exam course (its teachers and
  assistants, platform admins); 404 for a course that is not an exam course. Counts and content ids only.
- `GET /courses/{course_id}/content-links`: `course:content.read_admin` on any course; the lesson course's content-link
  warning counts (`modules.content_links`; zeros for a course that is not a lesson course). Read-only.
- `GET /admin/diagnostic-gate`, `PUT /admin/diagnostic-gate/{course_id} {owner_phone_ok}`: platform admin; the PUT is
  audited (`diagnostic.gate_update`).
- E5 `GET/PUT /admin/features/diagnostic {mode?, user_ids?, force?}`: platform admin; the rollout mode and allow-list
  (`access.rollout`), audited (`features.diagnostic_update`); `mode=on` answers 409 `diagnostic_gate_not_green` unless
  the gate is green or `force` is set (`gate.write_flag`)."""
from __future__ import annotations

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext, get_authz
from app.db.session import get_db
from app.lms.access import rollout
from app.lms.core.deps import require_platform_admin
from app.lms.core import ratelimit
from app.lms.core.errors import NotFound
from app.lms.courses import lesson_courses as lessons
from app.lms.courses import service as course_svc
from app.lms.modules import content_links
from app.lms.plans import coverage, gate, ids
from app.lms.plans import service as plan_svc
from app.lms.plans import schemas as sch
from app.models.user import User

router = APIRouter()
admin_router = APIRouter()

PLANS_POLICIES: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/courses/{course_id}/plan-coverage"): "course:content.read_admin",
    # audit 2026-12 §1: the teacher's warning on a lesson course page (counts only, read-only)
    ("GET", "/api/v1/courses/{course_id}/content-links"): "course:content.read_admin",
    ("GET", "/api/v1/admin/diagnostic-gate"): "platform_admin",
    ("PUT", "/api/v1/admin/diagnostic-gate/{course_id}"): "platform_admin",  # audited diagnostic.gate_update
    # E5: the diagnostic rollout switch (mode + allow-list); audited features.diagnostic_update
    ("GET", "/api/v1/admin/features/diagnostic"): "platform_admin",
    ("PUT", "/api/v1/admin/features/diagnostic"): "platform_admin",
    # D3: the caller's own plan; 404 while the diagnostic flag is off for the caller. The GET may write: a missing or
    # stale plan is built once from the caller's own answers (`plans.service.ensure_fresh`)
    ("GET", "/api/v1/courses/{course_id}/plan"): "course:course.read",
    ("PUT", "/api/v1/courses/{course_id}/plan"): "course:course.read",  # own exam date, weekly minutes, overrides
    # D3: staff read of one student's stored plan (teachers and assistants of the exam course; no rebuild)
    ("GET", "/api/v1/courses/{course_id}/people/{user_id}/plan"): "course:attempt.read_all",
}


def _own_exam(ctx: AuthzContext, course_id: uuid.UUID):
    if not gate.enabled(ctx.db, ctx.user.id):
        raise NotFound("Not found", code="not_found")
    course = course_svc.load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)
    if plan_svc.exam_profile(course) is None:
        raise NotFound("Not available for this course", code="plan_not_available")
    return course


@router.get("/courses/{course_id}/plan", response_model=sch.PlanOut)
def read_plan(course_id: uuid.UUID, lang: Optional[Literal["en", "ky", "ru"]] = None,
              ctx: AuthzContext = Depends(get_authz)):
    exam = _own_exam(ctx, course_id)
    if plan_svc.ensure_fresh(ctx.db, ctx.user.id, exam):
        ctx.db.commit()
    return plan_svc.read_plan(ctx.db, exam, ctx.user.id, language=lang)


@router.put("/courses/{course_id}/plan", response_model=sch.PlanOut)
def write_plan(course_id: uuid.UUID, data: sch.PlanIn, lang: Optional[Literal["en", "ky", "ru"]] = None,
               ctx: AuthzContext = Depends(get_authz)):
    exam = _own_exam(ctx, course_id)
    ratelimit.enforce(str(ctx.user.id), ratelimit.Limit("plan_write_10m", ids.PLAN_WRITE_PER_10M, 600))
    plan_svc.update_plan(ctx.db, exam, ctx.user.id, data)
    ctx.db.commit()
    return plan_svc.read_plan(ctx.db, exam, ctx.user.id, language=lang)


@router.get("/courses/{course_id}/people/{user_id}/plan", response_model=sch.PlanOut)
def staff_plan(course_id: uuid.UUID, user_id: str, lang: Optional[Literal["en", "ky", "ru"]] = None,
               ctx: AuthzContext = Depends(get_authz)):
    course = course_svc.load_course(ctx.db, course_id)
    course_svc.require_course(ctx, A.ATTEMPT_READ_ALL, course)
    if plan_svc.exam_profile(course) is None:
        raise NotFound("Not available for this course", code="plan_not_available")
    plan_svc.require_student(ctx.db, course, user_id)
    return plan_svc.read_plan(ctx.db, course, user_id, language=lang)


@router.get("/courses/{course_id}/plan-coverage", response_model=sch.PlanCoverageOut)
def plan_coverage(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    course = course_svc.load_course(ctx.db, course_id)
    course_svc.require_course(ctx, A.CONTENT_READ_ADMIN, course)
    return coverage.plan_coverage(ctx.db, course)


@router.get("/courses/{course_id}/content-links", response_model=content_links.ContentLinksOut)
def course_content_links(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    course = course_svc.load_course(ctx.db, course_id)
    course_svc.require_course(ctx, A.CONTENT_READ_ADMIN, course)
    return content_links.course_counts(ctx.db, course.id)


@admin_router.get("/diagnostic-gate", response_model=sch.DiagnosticGateOut)
def read_gate(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.read(db)


@admin_router.put("/diagnostic-gate/{course_id}", response_model=sch.GateCourseOut)
def write_gate(course_id: uuid.UUID, data: sch.DiagnosticGateIn, request: Request,
               admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.write(db, admin, course_id, data, request=request)


@admin_router.get("/features/diagnostic", response_model=rollout.FlagOut)
def read_diagnostic_flag(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.read_flag(db)


@admin_router.put("/features/diagnostic", response_model=rollout.FlagOut)
def write_diagnostic_flag(data: rollout.FlagIn, request: Request,
                          admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return gate.write_flag(db, admin, data, request=request)


__all__ = ["router", "admin_router", "PLANS_POLICIES"]
