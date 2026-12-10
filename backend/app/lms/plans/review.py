"""A module review quiz («Обзор модуля»), the one definition (docs/designs/one-course-per-exam.md, slice 1).

A module item that is a published, live quiz, not practice, not the profile's full mock, and either
- `placement = tests` (before the data move: reviews in a linked lesson course), or
- `placement = lesson`, NOT attached to a lesson page (`module_items.lesson_item_id` is null) and longer than a lesson
  check (published version with more than `INLINE_MAX_QUESTIONS` questions): after the move (owner Q1 2026-12-10)
  reviews sit in Уроки at the end of their module as their own row, while a lesson check is attached to its page and
  answered inline (`modules.content_links` counts the same long lesson quizzes as `reviews_in_lessons`).

The study plan's `review_first` (`plans.service._modules`, `exam_prep.space._plan_items`) reads it; the plan page's
«Повторить за 15 минут» (`PlanResult.tsx`) applies the placement and attachment part to the outline rows. A diagnostic
block never is a review."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import and_, or_, select

from app.lms.modules.ids import INLINE_MAX_QUESTIONS


def is_review(*, kind: Optional[str], placement: Optional[str], is_practice, status: Optional[str],
              preset: Optional[str], lesson_item_id, questions: Optional[int], mock_preset: Optional[str]) -> bool:
    if kind != "assignment" or is_practice or status != "published":
        return False
    if mock_preset is not None and preset == mock_preset:
        return False
    if placement == "tests":
        return True
    return placement == "lesson" and lesson_item_id is None and (questions or 0) > INLINE_MAX_QUESTIONS


def review_sql(item, assessment, mock_preset: Optional[str]):
    """`is_review` in SQL over a `ModuleItem` and its quiz's `Assessment` (outer-joined: a missing quiz is no review);
    the question count is the published version's (a correlated read by primary key)."""
    from app.lms.assessments.models import AssessmentVersion

    questions = (select(AssessmentVersion.item_count).where(AssessmentVersion.id == assessment.published_version_id)
                 .scalar_subquery())
    cond = [item.kind == "assignment", assessment.is_practice.is_(False), assessment.status == "published",
            assessment.deleted_at.is_(None),
            or_(assessment.placement == "tests",
                and_(assessment.placement == "lesson", item.lesson_item_id.is_(None),
                     questions > INLINE_MAX_QUESTIONS))]
    if mock_preset:
        cond.append(assessment.preset != mock_preset)
    return and_(*cond)


__all__ = ["is_review", "review_sql"]
