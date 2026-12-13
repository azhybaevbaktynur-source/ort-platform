"""Exam space routes (docs/designs/exam-space.md C.2, slice E1).

`GET /courses/{exam}/space`: `course.read` from the DB (`lesson_courses.require_member`: 403 `not_enrolled`), then
404 for a course without the exam-prep page. `GET /courses/{exam}/path` (E2) and `GET /courses/{exam}/progress` (E3)
follow the same gate. The exam space is on for everyone (owner 2026-12-09); its rollout flag was removed in one course
per exam slice 3 (docs/designs/one-course-per-exam.md)."""
from __future__ import annotations

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.core.authz import AuthzContext, get_authz
from app.lms.core import clock
from app.lms.courses import lesson_courses as lessons
from app.lms.courses.service import load_course
from app.lms.exam_prep import exam_progress
from app.lms.exam_prep import path as path_svc
from app.lms.exam_prep import space
from app.lms.exam_prep.service import require_exam_prep
from app.lms.exam_prep.space_schemas import ExamProgressOut, ExamSpaceOut, PathOut

router = APIRouter()

SPACE_POLICIES: dict[tuple[str, str], str] = {
    # course.read on the exam course from the DB
    ("GET", "/api/v1/courses/{course_id}/space"): "course:course.read",
    # Exam space E2 (B.3): «Путь», the same gate; reads the caller's own plan (the evaluator persists changed caches
    # as `GET /courses/{c}/modules` does)
    ("GET", "/api/v1/courses/{course_id}/path"): "course:course.read",
    # Exam space E3 (B.5): «Прогресс», the same gate; the caller's own rows
    ("GET", "/api/v1/courses/{course_id}/progress"): "course:course.read",
}


@router.get("/courses/{course_id}/space", response_model=ExamSpaceOut)
def exam_space(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)  # 403 `not_enrolled` before anything about the course's kind
    require_exam_prep(course)
    return space.space(ctx.db, course, ctx.user, now=clock.now())


@router.get("/courses/{course_id}/path", response_model=PathOut)
def exam_path(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    """Exam space E2: «Путь» (course.read, then exam-prep only, as the space read). perf 2026-12-13: sent as
    `path.slim` data (null optional item keys left out), serialized once (no response-model round trip)."""
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)
    require_exam_prep(course)
    return JSONResponse(path_svc.slim(path_svc.path(ctx.db, course, ctx.user, now=clock.now())))


@router.get("/courses/{course_id}/progress", response_model=ExamProgressOut)
def exam_progress_read(course_id: uuid.UUID, lang: Optional[Literal["en", "ky", "ru"]] = None,
                       ctx: AuthzContext = Depends(get_authz)):
    """Exam space E3: «Прогресс» (course.read, then exam-prep only, as the space read). `lang`: the
    reader's language for the G2 topic titles."""
    course = load_course(ctx.db, course_id)
    lessons.require_member(ctx, course)
    require_exam_prep(course)
    return exam_progress.exam_progress(ctx.db, course, ctx.user, now=clock.now(), language=lang)

