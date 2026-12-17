"""Exam profiles by key (code, like the templates: there is no profiles table)."""
from __future__ import annotations

from typing import Optional

from app.lms.taxonomy.base import ExamProfile
from app.lms.taxonomy.profiles.ort import ORT_PROFILE
from app.lms.taxonomy.profiles.ort_subject import ORT_SUBJECT_PROFILES

PROFILES: dict[str, ExamProfile] = {ORT_PROFILE.key: ORT_PROFILE,
                                    **{p.key: p for p in ORT_SUBJECT_PROFILES.values()}}  # ORT subject tests S2


def get(key: Optional[str]) -> Optional[ExamProfile]:
    return PROFILES.get(key) if key else None


__all__ = ["PROFILES", "get"]
