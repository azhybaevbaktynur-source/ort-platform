"""Exam space routes (docs/phases/EXAM_SPACE_DESIGN.md C.2, slice E1).

`GET /courses/{exam}/space`: 404 while the rollout flag is off for the caller (`space_flag`), then `course.read` from
the DB (`lesson_courses.require_member`: 403 `not_enrolled`), then 404 for a course without the exam-prep page. NOTE:
this GET may write: the logged fallback `exam_membership.heal` creates a missing implicit lesson course row (normally
written by the join and course write paths; owner answer Q1 d). `GET /courses/{exam}/path` (E2) and
`GET /courses/{exam}/progress` (E3) follow the same gate and fallback.

`GET/PUT /admin/features/exam-space`: the platform admin's allow-list of the flag (audited)."""
from __future__ import annotations

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.authz import AuthzContext, get_authz
from app.db.session import get_db
from app.lms.core import clock
from app.lms.core.deps import require_platform_admin
from app.lms.courses import lesson_courses as lessons
from app.lms.courses.service import load_course
from app.lms.exam_prep import exam_progress
from app.lms.exam_prep import path as path_svc
from app.lms.exam_prep import space, space_flag
from app.lms.exam_prep.service import require_exam_prep
from app.lms.exam_prep.space_schemas import ExamProgressOut, ExamSpaceOut, PathOut
from app.models.user import User

router = APIRouter()

SPACE_POLICIES: dict[tuple[str, str], str] = {
    # course.read on the exam course from the DB; 404 while the flag is off for the caller. The one GET that may
    # write: the logged membership fallback (`enrollments.exam_membership.heal`, EXAM_SPACE_DESIGN C.6)
    ("GET", "/api/v1/courses/{course_id}/space"): "course:course.read",
    # Exam space E2 (B.3): «Путь», the same gate; reads the caller's own lesson-course plans (the evaluator persists
    # changed caches as `GET /courses/{lc}/modules` does) and runs the same logged membership fallback
    ("GET", "/api/v1/courses/{course_id}/path"): "course:course.read",
    # Exam space E3 (B.5): «Прогресс», the same gate and the same logged membership fallback; the caller's own rows
    ("GET", "/api/v1/courses/{course_id}/progress"): "course:course.read",
    ("GET", "/api/v1/admin/features/exam-space"): "platform_admin",
    ("PUT", "/api/v1/admin/features/exam-space"): "platform_admin",  # audited features.exam_space_update
}


@router.get("/courses/{course_id}/space", response_model=ExamSpaceOut)
def exam_space(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    space_flag.require_enabled(ctx.db, ctx.user)
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)  # 403 `not_enrolled` before anything about the course's kind
    require_exam_prep(course)
    return space.space(ctx.db, course, ctx.user, now=clock.now())


@router.get("/courses/{course_id}/path", response_model=PathOut)
def exam_path(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    """Exam space E2: «Путь» (the flag, then course.read, then exam-prep only, as the space read)."""
    space_flag.require_enabled(ctx.db, ctx.user)
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)
    require_exam_prep(course)
    return path_svc.path(ctx.db, course, ctx.user, now=clock.now())


@router.get("/courses/{course_id}/progress", response_model=ExamProgressOut)
def exam_progress_read(course_id: uuid.UUID, lang: Optional[Literal["en", "ky", "ru"]] = None,
                       ctx: AuthzContext = Depends(get_authz)):
    """Exam space E3: «Прогресс» (the flag, then course.read, then exam-prep only, as the space read). `lang`: the
    reader's language for the G2 topic titles."""
    space_flag.require_enabled(ctx.db, ctx.user)
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)
    require_exam_prep(course)
    return exam_progress.exam_progress(ctx.db, course, ctx.user, now=clock.now(), language=lang)


@router.get("/admin/features/exam-space", response_model=space_flag.ExamSpaceFlagOut)
def get_exam_space_flag(admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return space_flag.read(db)


@router.put("/admin/features/exam-space", response_model=space_flag.ExamSpaceFlagOut)
def put_exam_space_flag(data: space_flag.ExamSpaceFlagIn, request: Request,
                        admin: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return space_flag.write(db, admin, data, request=request)
