"""Content links of lesson courses, a read-only staff warning (consistency audit 2026-12 §1, UI_CONTRACT §7.2).

A lesson course is a course linked to an exam (`exam_course_id`) or any course with live `placement = lesson` quizzes.
Per lesson course, three counts (live rows only: module, item, assignment and assessment not deleted; drafts count,
the studio's unpublished course too):

- `checks_unattached`: lesson-placement quizzes of at most `INLINE_MAX_QUESTIONS` questions whose module item has no
  `lesson_item_id` (they render as their own row and the full player instead of the inline check);
- `reviews_in_tests` (one course per exam, owner Q1 2026-12-10: module reviews live in Уроки, `placement = lesson`):
  plain quizzes (preset `none`, not practice) still in `placement = tests` held by a module item of an exam-scope course
  (linked to an exam, or the exam course itself: a template with a mock preset); they show in no Уроки row. A long
  lesson-placement quiz on its own row is the correct review (`plans.review`) and is not warned about;
- `videos_unattached`: video items without `lesson_item_id`.

Questions: the published version's `item_count`, else the draft's items (a pick counts `pick_count`). Three aggregate
statements for any number of courses; no row of a bank or a quiz is loaded."""
from __future__ import annotations

import uuid
from typing import Iterable

from pydantic import BaseModel
from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.orm import Session

from app.lms.assessments.models import Assessment, AssessmentItem, AssessmentVersion
from app.lms.assignments.models import Assignment
from app.lms.course_videos.models import CourseVideo
from app.lms.courses.models import Course
from app.lms.modules.ids import INLINE_MAX_QUESTIONS
from app.lms.modules.models import CourseModule, ModuleItem


class ContentLinksOut(BaseModel):
    checks_unattached: int = 0
    reviews_in_tests: int = 0
    videos_unattached: int = 0


class CourseContentLinksOut(ContentLinksOut):
    course_id: uuid.UUID


def _draft_questions():
    return (select(func.coalesce(func.sum(case((AssessmentItem.kind == "question", 1),
                                               (AssessmentItem.kind == "pick", AssessmentItem.pick_count),
                                               else_=0)), 0))
            .where(AssessmentItem.assessment_id == Assessment.id)
            .correlate(Assessment).scalar_subquery())


def counts_by_course(db: Session, course_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, ContentLinksOut]:
    """`ContentLinksOut` per id of `course_ids` (zeros for a course that is not a lesson course)."""
    ids = list(dict.fromkeys(course_ids))
    out = {cid: ContentLinksOut() for cid in ids}
    if not ids:
        return out
    from app.lms.exam_prep.service import mock_presets

    questions = func.coalesce(AssessmentVersion.item_count, _draft_questions())
    exam_keys = list(mock_presets())
    exam_scope = or_(Course.exam_course_id.is_not(None),
                     Course.template_key.in_(exam_keys) if exam_keys else false())
    quizzes = (select(CourseModule.course_id.label("cid"),
                      case((ModuleItem.lesson_item_id.is_(None), 1), else_=0).label("free"),
                      case((Assessment.placement == "lesson", 1), else_=0).label("lesson"),
                      case((and_(Assessment.placement == "tests", Assessment.preset == "none",
                                 Assessment.is_practice.is_(False), exam_scope), 1), else_=0).label("stray"),
                      questions.label("q"))
               .select_from(ModuleItem)
               .join(CourseModule, CourseModule.id == ModuleItem.module_id)
               .join(Course, Course.id == CourseModule.course_id)
               .join(Assignment, Assignment.id == ModuleItem.assignment_id)
               .join(Assessment, Assessment.id == Assignment.assessment_id)
               .outerjoin(AssessmentVersion, AssessmentVersion.id == Assessment.published_version_id)
               .where(CourseModule.course_id.in_(ids), CourseModule.deleted_at.is_(None),
                      ModuleItem.deleted_at.is_(None), ModuleItem.kind == "assignment",
                      Assignment.kind == "quiz", Assignment.deleted_at.is_(None),
                      Assessment.deleted_at.is_(None), Assessment.placement.in_(("lesson", "tests")))
               .subquery())
    q = quizzes.c
    small_check = and_(q.lesson == 1, q.free == 1, q.q <= INLINE_MAX_QUESTIONS)
    with_quizzes = set()
    for cid, lessons, unattached, stray in db.execute(
            select(q.cid, func.sum(q.lesson), func.sum(case((small_check, 1), else_=0)), func.sum(q.stray))
            .group_by(q.cid)).all():
        if lessons:
            with_quizzes.add(cid)
        out[cid] = ContentLinksOut(checks_unattached=int(unattached or 0), reviews_in_tests=int(stray or 0))

    linked = set(db.execute(select(Course.id).where(Course.id.in_(ids), Course.exam_course_id.is_not(None))).scalars())
    lesson_courses = list(linked | with_quizzes)
    if lesson_courses:
        for cid, n in db.execute(
                select(CourseModule.course_id, func.count())
                .select_from(ModuleItem)
                .join(CourseModule, CourseModule.id == ModuleItem.module_id)
                .outerjoin(CourseVideo, CourseVideo.id == ModuleItem.video_id)
                .where(CourseModule.course_id.in_(lesson_courses), CourseModule.deleted_at.is_(None),
                       ModuleItem.deleted_at.is_(None), ModuleItem.kind == "video",
                       ModuleItem.lesson_item_id.is_(None),
                       or_(ModuleItem.video_id.is_(None), CourseVideo.deleted_at.is_(None)))
                .group_by(CourseModule.course_id)).all():
            out[cid].videos_unattached = int(n or 0)
    return out


def course_counts(db: Session, course_id: uuid.UUID) -> ContentLinksOut:
    return counts_by_course(db, [course_id])[course_id]


def total(rows: Iterable[ContentLinksOut]) -> ContentLinksOut:
    rows = list(rows)
    return ContentLinksOut(checks_unattached=sum(r.checks_unattached for r in rows),
                           reviews_in_tests=sum(r.reviews_in_tests for r in rows),
                           videos_unattached=sum(r.videos_unattached for r in rows))


__all__ = ["ContentLinksOut", "CourseContentLinksOut", "counts_by_course", "course_counts", "total"]
