"""`CourseOut.profile` (COURSE_GENERALITY_AUDIT 4.4): the compact, code-defined profile the frontend reads instead of
its own copies of the part and subject lists. Labels are i18n keys, icons are names."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from app.lms.taxonomy.base import ExamProfile


class ProfilePartOut(BaseModel):
    key: str
    label_key: str
    short_key: str
    icon: str


class ProfileSubjectOut(BaseModel):
    key: str
    label_key: str
    icon: str
    parts: list[str]


class ProfileOut(BaseModel):
    key: str
    parts: list[ProfilePartOut]
    subjects: list[ProfileSubjectOut]
    neutral_subject: Optional[str] = None
    mock_label_key: Optional[str] = None  # ORT subject tests S2: «Предметный тест»; null = `exam.mock.title`


def profile_out(profile: Optional[ExamProfile]) -> Optional[ProfileOut]:
    if profile is None:
        return None
    return ProfileOut(
        key=profile.key,
        parts=[ProfilePartOut(key=p.key, label_key=p.label_key, short_key=p.short_key, icon=p.icon)
               for p in profile.parts],
        subjects=[ProfileSubjectOut(key=s.key, label_key=s.label_key, icon=s.icon, parts=list(s.parts))
                  for s in profile.subjects],
        neutral_subject=profile.neutral_subject, mock_label_key=profile.mock_label_key)


__all__ = ["ProfileOut", "ProfilePartOut", "ProfileSubjectOut", "profile_out"]
