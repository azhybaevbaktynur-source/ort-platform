"""Student diagnostic routes (DIAGNOSTIC_ONBOARDING_DESIGN C.6; slice D2), prefix /courses. Behind `LMS_DIAGNOSTIC`
(404 when off for the caller) and only for an exam course whose profile has a diagnostic (404 otherwise).

- `GET  /courses/{exam}/plan/diagnostic`: the caller's set (blocks, honest minutes, state); the first read of an
  available set records `diagnostic_offered_at` (onboarding funnel, C.10).
- `POST /courses/{exam}/plan/diagnostic/start`: resume the open block or start the next one (continuous flow: the
  runner calls it after every block); 409 `diagnostic_missing` / `diagnostic_done`; the engine's `attempts_exhausted`
  and start limit apply. Students only (403 for staff).
- `POST /courses/{exam}/plan/diagnostic/skip`: «Пропустить» (`diagnostic_skipped_at`). Students only.

Afterwards the blocks' quiz statistics (and their measured `median_seconds`) are refreshed in the background when they
changed and are older than `STATS_REFRESH_S`, at most once per exam per `STATS_REFRESH_S` per process."""
from __future__ import annotations

import logging
import threading
import time
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response

from app.core.authz import A, AuthzContext, get_authz
from app.lms.core import clock
from app.lms.core.deps import client_ip_hash
from app.lms.core.errors import NotFound
from app.lms.courses.service import load_course, require_course
from app.lms.diagnostic import flag, service
from app.lms.diagnostic import schemas as sch

router = APIRouter()
log = logging.getLogger("app.diagnostic")

DIAGNOSTIC_POLICIES: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/courses/{course_id}/plan/diagnostic"): "course:course.read",
    ("POST", "/api/v1/courses/{course_id}/plan/diagnostic/start"): "course:assessment.take+ratelimit",
    ("POST", "/api/v1/courses/{course_id}/plan/diagnostic/skip"): "course:assessment.take",
}

STATS_REFRESH_S = 600
_last_refresh: dict = {}
_refresh_lock = threading.Lock()


def _exam(ctx: AuthzContext, course_id: uuid.UUID, action: str):
    course = load_course(ctx.db, course_id)
    require_course(ctx, action, course)
    flag.require_enabled(ctx.db, ctx.user)
    if service.profile_of(course) is None:
        raise NotFound("Not available for this course", code="not_found")
    return course


def refresh_stats(exam_id: uuid.UUID) -> None:
    """Background task: refresh each published block's statistics (median working time) when stale. Never raises."""
    from app.db.session import SessionLocal
    from app.lms.assessments.models import Assessment
    from app.lms.statistics import service as stats

    db = SessionLocal()
    try:
        for b in service.published_blocks(db, exam_id):
            a = db.get(Assessment, b.id)
            if a is not None:
                stats.refresh_if_stale(db, a, b.version_id, min_age_s=STATS_REFRESH_S)
    except Exception:
        log.exception("diagnostic stats refresh failed")
    finally:
        db.close()


def _maybe_refresh(background: BackgroundTasks, exam_id: uuid.UUID) -> None:
    now = time.monotonic()
    with _refresh_lock:
        last = _last_refresh.get(exam_id)
        if last is not None and now - last < STATS_REFRESH_S:
            return
        _last_refresh[exam_id] = now
    background.add_task(refresh_stats, exam_id)


def reset_refresh_state() -> None:
    with _refresh_lock:
        _last_refresh.clear()


@router.get("/{course_id}/plan/diagnostic", response_model=sch.DiagnosticSetOut)
def read_diagnostic(course_id: uuid.UUID, background: BackgroundTasks, ctx: AuthzContext = Depends(get_authz)):
    exam = _exam(ctx, course_id, A.COURSE_READ)
    view = service.read_set(ctx.db, ctx.user.id, exam)
    if ctx.role_for(exam.id) in service.STUDENT_ROLES:
        service.mark_offered(ctx.db, ctx.user.id, exam, view, clock.now())
    _maybe_refresh(background, exam.id)
    return view.out


@router.post("/{course_id}/plan/diagnostic/start", response_model=sch.DiagnosticStartOut)
def start_diagnostic(course_id: uuid.UUID, request: Request, response: Response, background: BackgroundTasks,
                     ctx: AuthzContext = Depends(get_authz)):
    exam = _exam(ctx, course_id, A.ASSESSMENT_TAKE)
    out = service.start(ctx.db, ctx, exam, now=clock.now(), ip_hash=client_ip_hash(request))
    response.status_code = 201 if out.created else 200
    _maybe_refresh(background, exam.id)
    return out


@router.post("/{course_id}/plan/diagnostic/skip", response_model=sch.DiagnosticSetOut)
def skip_diagnostic(course_id: uuid.UUID, ctx: AuthzContext = Depends(get_authz)):
    exam = _exam(ctx, course_id, A.ASSESSMENT_TAKE)
    return service.skip(ctx.db, ctx, exam, now=clock.now())


__all__ = ["router", "DIAGNOSTIC_POLICIES", "refresh_stats", "reset_refresh_state"]
