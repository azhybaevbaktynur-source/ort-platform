"""Exam taxonomy (docs/phases/COURSE_GENERALITY_AUDIT.md 4, slice G1): exam profiles in code and the course resolver.
Light on purpose: `modules.ids` imports the ORT profile at model load."""
from app.lms.taxonomy.base import ExamProfile, Part, Subject
from app.lms.taxonomy.resolver import profile_for, template_profile

__all__ = ["ExamProfile", "Part", "Subject", "profile_for", "template_profile"]
