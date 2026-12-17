"""Course use cases. Services own the transaction: one commit at the end, LMSError before it."""
from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Literal, Optional

from fastapi import Request
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authz import A, AuthzContext, require
from app.lms.audit import service as audit
from app.lms.core.errors import Conflict, Forbidden, LMSError, NotFound, ValidationFailed
from app.lms.core.models import utcnow
from app.lms.core.pagination import _coerce, clamp_limit, decode_cursor, encode_cursor
from app.lms.courses.models import Course
from app.lms.courses.schemas import CourseCreateIn, CourseUpdateIn
from app.lms.enrollments.models import Enrollment, EnrollmentEvent
from app.lms.templates import registry as template_registry
from app.lms.templates.ort_subject import E_SUBJECT_KEY_REQUIRED, ORT_SUBJECT_KEY, course_subject_for
from app.lms.assessments.rules import ORT_SUBJECT_KEYS
from app.models.user import User

JOIN_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
JOIN_CODE_RE = re.compile(r"^[23456789A-HJKMNP-Z]{8}$")
Transition = Literal["publish", "unpublish", "conclude", "reopen"]
_TRANSITIONS = {
    "publish": ("draft", "published"),
    "unpublish": ("published", "draft"),
    "conclude": ("published", "concluded"),
    "reopen": ("concluded", "published"),
}


def generate_join_code() -> str:
    return "".join(secrets.choice(JOIN_ALPHABET) for _ in range(8))


def normalize_join_code(raw: str) -> str:
    return re.sub(r"[\s\-]", "", raw or "").upper()


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def not_found_course() -> NotFound:
    return NotFound("Course not found", code="course_not_found")


def load_course(db: Session, course_id: uuid.UUID, *, include_deleted: bool = False, for_update: bool = False) -> Course:
    stmt = select(Course).where(Course.id == course_id)
    if not include_deleted:
        stmt = stmt.where(Course.deleted_at.is_(None))
    if for_update:
        stmt = stmt.with_for_update()
    course = db.execute(stmt).scalar_one_or_none()
    if course is None:
        raise not_found_course()
    return course


def lock_course(db: Session, course: Course) -> Course:
    """Re-read the row FOR UPDATE (no-op ordering on SQLite; proven on PG)."""
    db.refresh(course, with_for_update=True)
    return course


# --- Phase 8b S1 begin --- (PHASE_8B_DESIGN 5.1: a template's sandbox course is reachable only through assessment,
# quiz-editor, attempt and bank routes; every course-level write refuses it)
SANDBOX_COURSE = "sandbox_course"  # = exam_templates.ids.E_SANDBOX_COURSE


def assert_not_sandbox(course: Course) -> None:
    if course.sandbox_for_template_id is not None:
        raise Conflict("This course belongs to an exam template preview", code=SANDBOX_COURSE)
# --- Phase 8b S1 end ---


def require_course(ctx: AuthzContext, action: str, course: Course) -> None:
    """authz.require with one 404 code, so 'missing', 'deleted' and 'not yours' look the same."""
    try:
        require(ctx, action, course)
    except NotFound:
        raise not_found_course() from None


def add_event(db: Session, enrollment: Enrollment, event: str, actor_id: Optional[str], *,
              from_role: Optional[str] = None, to_role: Optional[str] = None,
              from_state: Optional[str] = None, to_state: Optional[str] = None,
              details: Optional[dict] = None) -> EnrollmentEvent:
    ev = EnrollmentEvent(
        enrollment_id=enrollment.id, course_id=enrollment.course_id, actor_id=actor_id, event=event,
        from_role=from_role, to_role=to_role, from_state=from_state, to_state=to_state, details=details,
    )
    db.add(ev)
    return ev


def active_student_count(db: Session, course_id: uuid.UUID) -> int:
    return db.execute(
        select(func.count()).select_from(Enrollment).where(
            Enrollment.course_id == course_id, Enrollment.role == "student", Enrollment.state == "active",
            Enrollment.is_test_student.is_(False),
        )
    ).scalar_one()


def get_enrollment(db: Session, course_id: uuid.UUID, user_id: str) -> Optional[Enrollment]:
    return db.execute(
        select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.user_id == user_id)
    ).scalar_one_or_none()


def _is_join_code_conflict(exc: IntegrityError) -> bool:
    return "join_code" in str(exc.orig)


# --- Phase 6 S1 begin --- (PHASE_6_DESIGN 2.2: course creation inside an organization)
def _owner_ok(db: Session, user: User, organization_id) -> bool:
    """A course owner: an enabled, active member of the course's organization (every transfer path: owner,
    org admin and platform admin). Teacher approval or platform admin status alone is not enough."""
    from app.lms.organizations.service import is_active_member

    if user.disabled_at is not None:
        return False
    return organization_id is not None and is_active_member(db, organization_id, user.id)


def _resolve_creation(db: Session, actor: User, data: CourseCreateIn, organization_id=None):
    """(organization id, owner User, template fields) for a new course, or the LMSError of the design."""
    from app.lms.organizations import defaults as org_defaults
    from app.lms.organizations import service as orgs
    from app.lms.organizations.models import Organization

    if organization_id is not None and data.organization_id is not None and data.organization_id != organization_id:
        raise ValidationFailed("organization_id does not match the route", code="organization_mismatch")
    oid = organization_id or data.organization_id
    eligible = orgs.creator_organizations(db, actor.id)
    if oid is None:
        if not eligible and actor.is_platform_admin:
            eligible = [org_defaults.ensure_platform_org(db.connection())]
        if not eligible:
            raise Forbidden("Teacher approval required", code="teacher_not_approved")
        if len(eligible) > 1:
            raise ValidationFailed("Choose an organization", code="organization_required",
                                   details={"organization_ids": [str(e) for e in eligible]})
        oid = eligible[0]
    org = db.execute(select(Organization).where(Organization.id == oid, Organization.deleted_at.is_(None))
                     ).scalar_one_or_none()
    if org is None:
        raise orgs.org_not_found()
    from app.lms.organizations import tree as org_tree

    # fb8 review fix 1: tree-aware on the loaded row (an admin of an ancestor school counts), one SQL
    org_admin = actor.is_platform_admin or org_tree.is_org_admin_in_tree(db, actor.id, org)
    member = org_admin or orgs.is_active_member(db, org.id, actor.id)
    if not actor.is_platform_admin:
        if not member:
            raise orgs.org_not_found()
        if org.status != "active":
            raise orgs.org_suspended_error()
        if oid not in eligible:
            raise Forbidden("Course creation is not allowed in this organization",
                            code="course_creation_not_allowed")
    owner = actor
    if data.owner_id is not None and data.owner_id != actor.id:
        if not org_admin:
            raise Forbidden("Only an organization admin can assign the owner", code="owner_assignment_not_allowed")
        owner = db.get(User, data.owner_id)
        if owner is None or owner.disabled_at is not None or not orgs.is_active_member(db, org.id, owner.id):
            raise ValidationFailed("The owner must be an active member of the organization", code="invalid_owner")
    template: dict = {}
    if data.template_key is not None:
        if data.template_key not in orgs.KNOWN_TEMPLATE_KEYS:
            raise ValidationFailed("Unknown template", code="unknown_template")
        if not orgs.has_active_grant(db, org.id, data.template_key):
            raise Forbidden("The template is not granted to this organization", code="template_not_granted")
        template = dict(
            template_key=data.template_key, template_version=orgs.KNOWN_TEMPLATE_KEYS[data.template_key],
            template_locked=True, template_settings=_template_settings(data),
        )
        family = template_registry.get(data.template_key).exam_family
        if family is not None:
            # STUDENT_IA_DESIGN 6.1 (as the 0033 backfill and `ort_course_fields`); ORT subject tests S2: from the template
            template["exam_family"] = family
        if data.template_key == ORT_SUBJECT_KEY:  # the course subject follows the subject test (design 3.4)
            template["subject"] = course_subject_for(template["template_settings"]["subject_key"],
                                                     data.default_language)
    return org.id, owner, template


def _template_settings(data: CourseCreateIn) -> dict:
    """`courses.template_settings` of a new template course: the exam language for an ORT-family template; the
    subject test key for `ort_subject` (422 `subject_key_required` when missing or not an ORT subject key)."""
    if not template_registry.is_ort_template(data.template_key):
        return {}
    out = {"language": data.default_language}
    if data.template_key == ORT_SUBJECT_KEY:
        if data.subject_key not in ORT_SUBJECT_KEYS:
            raise ValidationFailed("Choose the subject of the subject test course", code=E_SUBJECT_KEY_REQUIRED,
                                   details=[{"loc": ["subject_key"], "msg": E_SUBJECT_KEY_REQUIRED,
                                             "allowed": list(ORT_SUBJECT_KEYS)}])
        out["subject_key"] = data.subject_key
    return out
# --- Phase 6 S1 end ---


# ---------------------------------------------------------------- create

def create_course(db: Session, actor: User, data: CourseCreateIn, *, organization_id=None,
                  request: Optional[Request] = None, acting_as: Optional[str] = None) -> Course:
    org_id, owner, template = _resolve_creation(db, actor, data, organization_id)  # Phase 6 S1
    # Phase 9 S1: a new course is private and has no form yet, so a form mode is always refused here
    _check_enrollment_mode(db, None, data.enrollment_mode, "private", template.get("template_key"))
    owner_id = owner.id
    db.commit()  # ends the read transaction (and a platform-org insert), so the course row is the first write below
    now = utcnow()
    course = None
    for _ in range(5):
        # The course row is the first write of the transaction, so a failed attempt can be rolled back whole.
        candidate = Course(
            owner_id=owner_id, title=data.title, description=data.description, languages=list(data.languages),
            default_language=data.default_language, status="draft", visibility="private",
            enrollment_mode=data.enrollment_mode, join_code=generate_join_code(),
            join_code_rotated_at=now, enrollment_limit=data.enrollment_limit,
            starts_at=_aware(data.starts_at), ends_at=_aware(data.ends_at), settings={},
            organization_id=org_id, **template,
            home_kind=_default_home_kind(template.get("template_key")),  # --- Phase 8a S3 --- (one line)
        )
        db.add(candidate)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            if not _is_join_code_conflict(exc):
                raise
            continue
        course = candidate
        break
    if course is None:
        raise Conflict("Could not allocate a join code", code="join_code_exhausted")
    enr = Enrollment(course_id=course.id, user_id=owner_id, role="teacher", state="active", source="owner",
                     activated_at=now)
    db.add(enr)
    db.flush()
    add_event(db, enr, "created", actor.id, to_role="teacher", to_state="active")
    # --- Phase 6 S1 begin --- (org admin / platform admin creating for an owner: audited)
    if owner_id != actor.id or organization_id is not None:
        audit.record(db, actor=actor, action="organization.course.create", target_type="course",
                     target_id=str(course.id),
                     details={"organization_id": str(org_id), "owner_id": owner_id,
                              "template_key": template.get("template_key"),
                              # item 4: the capacity derived by `load_org_as_admin` on /org routes
                              **({"acting_as": acting_as} if acting_as else {})}, request=request)
    # --- Phase 6 S1 end ---
    db.commit()
    return course


# ---------------------------------------------------------------- update

_ENROLLMENT_FIELDS = ("enrollment_mode", "enrollment_limit", "visibility")


def update_course(db: Session, ctx: AuthzContext, course: Course, data: CourseUpdateIn) -> Course:
    require_course(ctx, A.COURSE_UPDATE, course)
    assert_not_sandbox(course)  # Phase 8b S1
    fields = {k: getattr(data, k) for k in data.model_fields_set}
    if any(k in fields for k in _ENROLLMENT_FIELDS):
        require_course(ctx, A.ROSTER_MANAGE, course)
    for key in ("title", "languages", "default_language", "enrollment_mode", "visibility"):
        if key in fields and fields[key] is None:
            raise ValidationFailed(f"{key} cannot be null")

    if "enrollment_limit" in fields:
        lock_course(db, course)
        limit = fields["enrollment_limit"]
        if limit is not None and limit < active_student_count(db, course.id):
            raise Conflict("Limit is below the current number of students", code="limit_below_current")
    if "enrollment_mode" in fields or "visibility" in fields:  # --- Phase 9 S1 --- (design 4.6 mode rules)
        _check_enrollment_mode(db, course, fields.get("enrollment_mode", course.enrollment_mode),
                               fields.get("visibility", course.visibility), course.template_key)

    languages = list(fields["languages"]) if "languages" in fields else list(course.languages)
    if len(set(languages)) != len(languages) or not languages:
        raise ValidationFailed("languages must be unique and non-empty")
    default_language = fields.get("default_language") or course.default_language
    if default_language not in languages:
        raise ValidationFailed("default_language must be one of languages")

    def _fit(name: str, explicit: bool, current: Optional[dict]) -> Optional[dict]:
        value = fields[name] if explicit else current
        if value is None:
            return None
        if explicit and not set(value) <= set(languages):
            raise ValidationFailed(f"{name} has keys outside languages")
        return {k: v for k, v in value.items() if k in languages}

    title = _fit("title", "title" in fields, course.title)
    if not title or not (title.get(default_language) or "").strip():
        raise ValidationFailed("Title in the default language is required", code="title_required")
    description = _fit("description", "description" in fields, course.description)

    starts = _aware(fields["starts_at"]) if "starts_at" in fields else _aware(course.starts_at)
    ends = _aware(fields["ends_at"]) if "ends_at" in fields else _aware(course.ends_at)
    if starts and ends and ends <= starts:
        raise ValidationFailed("ends_at must be after starts_at")

    exam_link = _check_exam_link(db, ctx, course, fields)  # TEACHER_TO_STUDENT_MAP 2.2 (validates only)
    family = _check_exam_family(db, ctx, course, fields, exam_link)  # STUDENT_IA_DESIGN 6.1 (validates only)
    _apply_home(db, course, fields)  # --- Phase 8a S3 --- (one line; validates before any field is set)
    # --- Exam prep S2 begin --- (the exam date of an exam-prep course; validated before any field is set)
    if "exam_date" in fields:
        from app.lms.exam_prep import layout as exam_layout

        if not exam_layout.is_exam_prep(course):
            raise ValidationFailed("This course has no exam date", code="exam_date_not_supported")
        value = fields["exam_date"]
        if value is not None and not (exam_layout.EXAM_DATE_MIN <= value <= exam_layout.EXAM_DATE_MAX):
            raise ValidationFailed("Exam date out of range", code="exam_date_invalid")
        exam_layout.apply_exam_date(course, value)
    # --- Exam prep S2 end ---
    from app.lms.courses import listing as course_listing  # step 3b S1: link access and the catalog listing

    course_listing.apply_course_update(db, ctx, course, fields, title=title, description=description)
    course.title, course.description = title, description
    course.languages, course.default_language = languages, default_language
    course.starts_at, course.ends_at = starts, ends
    for key in _ENROLLMENT_FIELDS:
        if key in fields:
            setattr(course, key, fields[key])
    if exam_link is not _NO_LINK_CHANGE:
        course.exam_course_id = exam_link
    if family is not _NO_LINK_CHANGE:
        course.exam_family, course.subject = family
    db.commit()
    return course


# --- TEACHER_TO_STUDENT_MAP 2.2 begin --- (a platform lesson course attached to a platform exam-prep course)
_NO_LINK_CHANGE = object()


def _check_exam_link(db: Session, ctx: AuthzContext, course: Course, fields: dict):
    """The new `exam_course_id` (None clears) or `_NO_LINK_CHANGE`. 422 unless the caller is a platform admin
    (`exam_link_forbidden`). One course per exam (2026-12-10): a new link (any target) is refused
    (`exam_link_retired`); clearing an existing link is allowed. Sending the current value is a no-op (no check)."""
    if "exam_course_id" not in fields or fields["exam_course_id"] == course.exam_course_id:
        return _NO_LINK_CHANGE
    target_id = fields["exam_course_id"]
    if not getattr(ctx.user, "is_platform_admin", False):
        raise ValidationFailed("Only a platform administrator links a course to an exam", code="exam_link_forbidden")
    if target_id is None:
        return None
    # one course per exam (owner 2026-12-10, docs/designs/one-course-per-exam.md): lessons live in the exam course
    # itself, so no new link is made; an existing link stays readable and can still be cleared (above)
    raise ValidationFailed("Lessons live in the exam course; a course is no longer linked to an exam",
                           code="exam_link_retired")
# --- TEACHER_TO_STUDENT_MAP 2.2 end ---


# --- STUDENT_IA_DESIGN 6.1 begin --- (exam family and subject: grouping only; `is_exam_prep` still drives the header)
def _check_exam_family(db: Session, ctx: AuthzContext, course: Course, fields: dict, exam_link):
    """The new `(exam_family, subject)` or `_NO_LINK_CHANGE`. Sending the current values is a no-op (no check), like
    the exam link. Otherwise 422 unless: the caller is a platform admin and the course a platform course
    (`exam_family_forbidden`); the family is null or in `FAMILIES` (`exam_family_invalid`); the subject is null or in
    `SUBJECTS` and has a family (`subject_invalid`). A new exam link (`exam_link`, a target id) gives a course without a
    family the target's family when this request names none."""
    from app.lms.courses import exam_families as reg

    family = fields.get("exam_family", course.exam_family)
    subject = fields.get("subject", course.subject)
    if (family, subject) != (course.exam_family, course.subject):
        if not getattr(ctx.user, "is_platform_admin", False) or not _platform_course(db, course):
            raise ValidationFailed("Only a platform administrator sets the exam of a platform course",
                                   code=reg.E_FAMILY_FORBIDDEN)
        if family is not None and family not in reg.FAMILIES:
            raise ValidationFailed("Unknown exam family", code=reg.E_FAMILY_INVALID,
                                   details=[{"loc": ["exam_family"], "msg": reg.E_FAMILY_INVALID}])
        if subject is not None and (subject not in reg.SUBJECTS or family is None):
            raise ValidationFailed("Unknown subject, or a subject without an exam family", code=reg.E_SUBJECT_INVALID,
                                   details=[{"loc": ["subject"], "msg": reg.E_SUBJECT_INVALID}])
        return family, subject
    if exam_link is not _NO_LINK_CHANGE and exam_link is not None and course.exam_family is None \
            and "exam_family" not in fields:
        target = db.get(Course, exam_link)  # read by `_check_exam_link` already: in the session
        if target is not None and target.exam_family is not None:
            return target.exam_family, course.subject
    return _NO_LINK_CHANGE


def _platform_course(db: Session, course: Course) -> bool:
    from app.lms.modules.service import is_platform_course

    return is_platform_course(db, course)
# --- STUDENT_IA_DESIGN 6.1 end ---


# --- Phase 9 S1 begin --- (PHASE_9_DESIGN 4.6, invariant 9: enrollment mode rules)
def _check_enrollment_mode(db: Session, course: Optional[Course], mode: str, visibility: str,
                           template_key: Optional[str]) -> None:
    """Form modes (`form_auto`, `form_review`): refused on ORT template courses (422 `template_locked`), refused
    on a private course (422 `form_needs_catalog`: the landing of a private course is 404, a dead end) and refused
    without an active form (422 `form_required`). Leaving a form mode is always allowed (pending applications stay
    decidable). Called when `enrollment_mode` or `visibility` is written, so a form-mode course cannot go private."""
    from app.lms.enrollment_forms import ids as form_ids
    from app.lms.enrollment_forms.models import EnrollmentForm

    if mode not in form_ids.FORM_MODES:
        return

    def refuse(msg: str, code: str, loc: str = "enrollment_mode") -> ValidationFailed:
        return ValidationFailed(msg, code=code, details=[{"loc": [loc], "msg": code}])

    if template_registry.is_ort_template(template_key):
        raise refuse("Fixed by the course template", form_ids.E_TEMPLATE_LOCKED)
    if visibility != "catalog":
        raise refuse("Enrollment forms need a catalog-visible course", form_ids.E_FORM_NEEDS_CATALOG, "visibility")
    active = course is not None and db.execute(select(EnrollmentForm.id).where(
        EnrollmentForm.course_id == course.id, EnrollmentForm.status == "active")).first() is not None
    if not active:
        raise refuse("An active enrollment form is required", form_ids.E_FORM_REQUIRED)
# --- Phase 9 S1 end ---


# --- Phase 8a S3 begin --- (course home and student tabs, PHASE_8A_DESIGN 5.5, 8.2, invariant 7, P8A-7)
def _default_home_kind(template_key: Optional[str]) -> str:
    """`template.default_home_kind` of the new course (general: `modules`; ORT: `assignments`)."""
    from app.lms.templates import registry

    template = (registry.TEMPLATES.get(template_key) if template_key else None) or registry.GENERAL
    return template.default_home_kind


def _apply_home(db: Session, course: Course, fields: dict) -> None:
    """`PATCH` home_kind / home_page_id: 409 `template_locked` on ORT courses (`LOCK_HOME_KIND`); `page` needs a live
    page of this course (422 `home_page_invalid`); any other kind clears `home_page_id`."""
    if "home_kind" not in fields and "home_page_id" not in fields:
        return
    from app.lms.modules.ids import E_HOME_PAGE_INVALID
    from app.lms.pages.models import Page
    from app.lms.templates.base import LOCK_HOME_KIND
    from app.lms.templates.service import assert_not_locked

    assert_not_locked(course, LOCK_HOME_KIND)
    if "home_kind" in fields and fields["home_kind"] is None:
        raise ValidationFailed("home_kind cannot be null")
    kind = fields.get("home_kind") or course.home_kind
    page_id = fields["home_page_id"] if "home_page_id" in fields else course.home_page_id

    def invalid(msg: str) -> ValidationFailed:
        return ValidationFailed(msg, code=E_HOME_PAGE_INVALID, details=[{"loc": ["home_page_id"], "msg": msg}])

    if kind == "page":
        if page_id is None:
            raise invalid("A page is required for this course home")
        found = db.execute(select(Page.id).where(Page.id == page_id, Page.course_id == course.id,
                                                 Page.deleted_at.is_(None))).first()
        if found is None:
            raise invalid("Not a page of this course")
    else:
        if "home_page_id" in fields and fields["home_page_id"] is not None:
            raise invalid("home_page_id is only used with the page home")
        page_id = None
    course.home_kind, course.home_page_id = kind, page_id


def course_features(db: Session, course: Course):
    """Which student tabs have published content (design 8.2; STUDENT_IA_DESIGN 6.2.1): one statement of EXISTS over
    published, live rows (`feature_columns`), for every course."""
    from app.lms.courses.schemas import CourseFeaturesOut
    from app.lms.exam_prep.layout import is_exam_prep

    row = db.execute(select(*feature_columns(Course.id, utcnow())).where(Course.id == course.id)).one()
    return features_out(row, is_exam_prep(course))


def feature_columns(course_id, now: datetime) -> list:
    """The EXISTS behind `CourseFeaturesOut`, correlated on `course_id` (a column, so one statement serves a page of
    courses): lessons, modules, files, announcements, practice, exam tests, quiz assignments, hand-ins. `features_out`
    picks the exam-prep or the general variant of «Уроки» and «Тесты» (the template decides, in Python)."""
    from sqlalchemy import exists

    from app.lms.announcements.models import Announcement
    from app.lms.assessments.models import Assessment
    from app.lms.assignments.models import Assignment
    from app.lms.assignments.scopes import visible_condition
    from app.lms.course_files.models import CourseFile
    from app.lms.exam_prep.service import _visible_test
    from app.lms.modules.models import CourseModule, ModuleItem
    from app.lms.modules.service import lesson_exists

    return [
        # F5a (COURSE_LESSONS_DESIGN 3, L7): an exam-prep course's "Уроки" entry needs at least one lesson; teacher
        # courses keep the 8a rule (a published live module)
        lesson_exists(course_id).label("f_lessons"),
        exists().where(CourseModule.course_id == course_id, CourseModule.deleted_at.is_(None),
                       CourseModule.published.is_(True)).label("f_modules"),
        exists().where(CourseFile.course_id == course_id, CourseFile.deleted_at.is_(None),
                       CourseFile.published.is_(True)).label("f_files"),
        exists().where(Announcement.course_id == course_id, Announcement.deleted_at.is_(None),
                       Announcement.published_at.isnot(None), Announcement.published_at <= now).label("f_news"),
        exists().where(Assessment.course_id == course_id, Assessment.deleted_at.is_(None),
                       Assessment.status == "published", Assessment.is_practice.is_(True)).label("f_practice"),
        # exam-prep courses: the student's test list (`exam_prep._visible_test`); others: the assignments list's quizzes
        # (practice quizzes are mirrored too: they are `practice`, not tests)
        exists().where(_visible_test(course_id)).label("f_exam_tests"),
        exists().where(Assignment.course_id == course_id, Assignment.kind == "quiz", visible_condition(),
                       Assessment.id == Assignment.assessment_id, Assessment.is_practice.is_(False),
                       Assessment.placement != "lesson"  # LESSON_COURSE_REQUESTS C2: a lesson quiz is not a test
                       ).label("f_quizzes"),
        exists().where(Assignment.course_id == course_id, Assignment.kind != "quiz", visible_condition()
                       ).label("f_hand_ins"),
        # C2: a published live lesson quiz held by a published live item of a published live module
        select(ModuleItem.id).join(CourseModule, CourseModule.id == ModuleItem.module_id)
        .join(Assignment, Assignment.id == ModuleItem.assignment_id)
        .join(Assessment, Assessment.id == Assignment.assessment_id)
        .where(CourseModule.course_id == course_id, CourseModule.deleted_at.is_(None),
               CourseModule.published.is_(True), ModuleItem.deleted_at.is_(None), ModuleItem.published.is_(True),
               Assignment.course_id == course_id, Assignment.kind == "quiz", visible_condition(),
               Assessment.placement == "lesson")
        .exists().label("f_lesson_quizzes"),
    ]


def features_out(row, exam_prep: bool):
    from app.lms.courses.schemas import CourseFeaturesOut

    return CourseFeaturesOut(
        modules=bool(row.f_lessons if exam_prep else row.f_modules), files=bool(row.f_files),
        announcements=bool(row.f_news), practice=bool(row.f_practice),
        tests=bool(row.f_exam_tests if exam_prep else row.f_quizzes), hand_ins=bool(row.f_hand_ins),
        lesson_quizzes=bool(row.f_lesson_quizzes))
# --- Phase 8a S3 end ---


# ---------------------------------------------------------------- lifecycle

def set_status(db: Session, ctx: AuthzContext, course: Course, transition: Transition) -> Course:
    require_course(ctx, A.COURSE_PUBLISH, course)
    assert_not_sandbox(course)  # Phase 8b S1: never published (publish, conclude, ...)
    before, after = _TRANSITIONS[transition]
    if transition == "unpublish":
        lock_course(db, course)
    if course.status != before:
        raise Conflict("Invalid status transition", code="invalid_transition")
    if transition == "unpublish" and active_student_count(db, course.id) > 0:
        raise Conflict("Course has students", code="has_students")
    now = utcnow()
    course.status = after
    if transition == "publish":
        course.published_at = now
    elif transition == "conclude":
        course.concluded_at = now
    elif transition == "reopen":
        course.concluded_at = None
    db.commit()
    return course


def soft_delete_course(db: Session, actor: User, course: Course, *, by_admin: bool = False,
                       reason: Optional[str] = None, request: Optional[Request] = None) -> None:
    assert_not_sandbox(course)  # Phase 8b S1
    if by_admin:
        if course.deleted_at is not None:
            raise Conflict("Course already deleted", code="already_deleted")
        audit.record(db, actor=actor, action="course.delete", target_type="course", target_id=str(course.id),
                     reason=reason, details={"status": course.status}, request=request)
    elif course.owner_id != actor.id:
        raise Forbidden("Only the owner can do this", code="owner_only")
    course.deleted_at = utcnow()
    course.deleted_by_id = actor.id
    db.commit()


def restore_course(db: Session, actor: User, course: Course, *, by_admin: bool = False,
                   reason: Optional[str] = None, request: Optional[Request] = None) -> Course:
    if not by_admin and course.owner_id != actor.id:
        raise not_found_course()
    if not by_admin and course.deleted_at is not None and course.deleted_by_id != actor.id:
        raise not_found_course()  # owner cannot undo an admin moderation delete
    # Phase 8b fix M2 (after the 404s, so non-owners learn nothing): route-facing only; a soft-deleted sandbox is
    # restored by `exam_templates.sandbox.ensure`, which never calls this
    assert_not_sandbox(course)
    if course.deleted_at is None:
        raise Conflict("Course is not deleted", code="not_deleted")
    course.deleted_at = None
    course.deleted_by_id = None
    course.status = "draft"
    if by_admin:
        owner_enr = get_enrollment(db, course.id, course.owner_id)
        if owner_enr is not None:
            add_event(db, owner_enr, "admin_restored", actor.id)
        audit.record(db, actor=actor, action="course.restore", target_type="course", target_id=str(course.id),
                     reason=reason, request=request)
    db.commit()
    return course


def transfer_ownership(db: Session, actor: User, course: Course, new_owner_id: str, *, by_admin: bool = False,
                       reason: Optional[str] = None, request: Optional[Request] = None) -> Course:
    assert_not_sandbox(course)  # Phase 8b fix M2: sandbox ownership follows the template, never transferred
    lock_course(db, course)
    # --- Phase 6 S1 begin --- (A13: an org admin of the course's organization reassigns the owner, audited)
    by_org_admin = False
    if not by_admin and course.owner_id != actor.id:
        from app.lms.organizations.service import is_active_member, is_org_admin

        if not is_org_admin(db, course.organization_id, actor.id):
            raise Forbidden("Only the owner can do this", code="owner_only")
        if not is_active_member(db, course.organization_id, new_owner_id):
            raise ValidationFailed("Invalid new owner", code="invalid_new_owner")
        by_admin = by_org_admin = True
    target = db.get(User, new_owner_id)
    if target is None or target.id == course.owner_id or not _owner_ok(db, target, course.organization_id):
        raise ValidationFailed("Invalid new owner", code="invalid_new_owner")
    # --- Phase 6 S1 end ---
    old_owner_id = course.owner_id
    target_enr = db.execute(
        select(Enrollment).where(Enrollment.course_id == course.id, Enrollment.user_id == target.id).with_for_update()
    ).scalar_one_or_none()
    if not by_admin:
        if target_enr is None or target_enr.state != "active" or target_enr.role != "teacher":
            raise ValidationFailed("Invalid new owner", code="invalid_new_owner")
    else:
        now = utcnow()
        if target_enr is None:
            target_enr = Enrollment(course_id=course.id, user_id=target.id, role="teacher", state="active",
                                    source="admin", activated_at=now)
            db.add(target_enr)
            db.flush()
        elif target_enr.state != "active" or target_enr.role != "teacher":
            target_enr.role, target_enr.state, target_enr.source = "teacher", "active", "admin"
            target_enr.activated_at, target_enr.removed_at, target_enr.removed_by_id = now, None, None
    old_enr = get_enrollment(db, course.id, old_owner_id)
    course.owner_id = target.id
    if old_enr is not None:
        add_event(db, old_enr, "owner_transferred_out", actor.id, details={"to_user_id": target.id})
    add_event(db, target_enr, "owner_transferred_in", actor.id, details={"from_user_id": old_owner_id})
    if by_admin:
        details = {"from_user_id": old_owner_id, "to_user_id": target.id}
        if by_org_admin:  # Phase 6 S1
            details["organization_id"] = str(course.organization_id)
        audit.record(db, actor=actor, action="course.transfer_ownership", target_type="course",
                     target_id=str(course.id), reason=reason, details=details, request=request)
    db.commit()
    return course


def regenerate_join_code(db: Session, ctx: AuthzContext, course: Course) -> Course:
    require_course(ctx, A.ROSTER_MANAGE, course)
    assert_not_sandbox(course)  # Phase 8b S1
    for _ in range(5):
        course.join_code = generate_join_code()
        course.join_code_rotated_at = utcnow()
        try:
            db.commit()
            return course
        except IntegrityError as exc:
            db.rollback()
            if not _is_join_code_conflict(exc):
                raise
            course = db.get(Course, course.id)
    raise Conflict("Could not allocate a join code", code="join_code_exhausted")


# ---------------------------------------------------------------- admin moderation

def set_unlisted(db: Session, actor: User, course: Course, *, unlisted: bool, reason: Optional[str],
                 request: Optional[Request] = None) -> Course:
    """Step 3b S1: «Снять с каталога» / «Вернуть» are the listing's block / relist (`courses.listing`)."""
    from app.lms.courses import listing as course_listing

    if unlisted:
        return course_listing.block(db, actor, course, reason, request=request)
    return course_listing.relist(db, actor, course, reason, request=request)


def admin_courses_query() -> Select:
    """Rows of (Course, owner User, active_student_count); the count is one correlated scalar subquery."""
    cnt = (
        select(func.count()).select_from(Enrollment)
        .where(Enrollment.course_id == Course.id, Enrollment.role == "student", Enrollment.state == "active",
               Enrollment.is_test_student.is_(False))
        .correlate(Course).scalar_subquery()
    )
    return select(Course, User, cnt.label("active_student_count")).join(User, User.id == Course.owner_id)


# ---------------------------------------------------------------- keyset pagination for multi-column rows

def paginate_rows(db: Session, stmt: Select, *, sort_col, id_col, entity_of: Callable[[Any], Any],
                  cursor: Optional[str] = None, limit: Optional[int] = None, descending: bool = True):
    """Like core.pagination.paginate but keeps full rows (joins). Returns (rows, next_cursor)."""
    limit = clamp_limit(limit)
    if cursor:
        c = decode_cursor(cursor)
        if "s" not in c or "i" not in c:
            raise ValidationFailed("Invalid cursor", code="invalid_cursor")
        s_val, i_val = _coerce(sort_col, c["s"]), _coerce(id_col, c["i"])
        if descending:
            cond = or_(sort_col < s_val, and_(sort_col == s_val, id_col < i_val))
        else:
            cond = or_(sort_col > s_val, and_(sort_col == s_val, id_col > i_val))
        stmt = stmt.where(cond)
    order = (sort_col.desc(), id_col.desc()) if descending else (sort_col.asc(), id_col.asc())
    rows = list(db.execute(stmt.order_by(*order).limit(limit + 1)).all())
    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = entity_of(rows[-1])
        next_cursor = encode_cursor({"s": getattr(last, sort_col.key), "i": getattr(last, id_col.key)})
    return rows, next_cursor


def like_escape(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------- Phase 4: grading settings and categories (3.3)

def _grading_imports():
    from app.lms.grading import repository as grading_repo
    from app.lms.grading.models import GradeCategory
    from app.lms.grading.schemes import load_usable_version

    return grading_repo, GradeCategory, load_usable_version


def grading_out(db: Session, ctx: AuthzContext, course: Course):
    """GET /courses/{c}/grading: staff get settings + categories + warnings; students an allow-list."""
    from app.lms.courses import schemas as cs

    grading_repo, _, _ = _grading_imports()
    require_course(ctx, A.CONTENT_READ, course)
    briefs = grading_repo.version_briefs(db, [course.grading_scheme_version_id])
    brief = briefs.get(course.grading_scheme_version_id)
    if ctx.role_for(course.id) not in ("teacher", "assistant"):
        from app.lms.assessments.schemas import scheme_student_ref

        return cs.CourseGradingStudentOut(total_mode=course.grading_total_mode or "points",
                                          scheme=scheme_student_ref(brief))
    categories = grading_repo.live_categories(db, course.id)
    warnings: list[str] = []
    if course.grading_total_mode == "weighted":
        if grading_repo.uncategorized_assessment_count(db, course.id):
            warnings.append("uncategorized_excluded")
        if not any(c.weight for c in categories):
            warnings.append("weights_all_zero")
    late = course.late_policy
    return cs.CourseGradingOut(
        total_mode=course.grading_total_mode or "points", grading_scheme_version_id=course.grading_scheme_version_id,
        scheme=cs.SchemeRefOut(**brief) if brief else None,
        late_policy=cs.LatePolicyOut(**late) if late else None,
        categories=category_outs(db, course, categories), warnings=warnings,
        grading_changed_at=course.grading_changed_at,
    )


def category_outs(db: Session, course: Course, categories: list) -> list:
    from app.lms.courses import schemas as cs

    grading_repo, _, _ = _grading_imports()
    counts = grading_repo.category_assessment_counts(db, course.id) if categories else {}
    return [cs.CategoryOut(id=c.id, title=c.title, weight=float(c.weight), position=c.position,
                           assessment_count=counts.get(c.id, 0)) for c in categories]


def update_grading_settings(db: Session, ctx: AuthzContext, course: Course, data) -> Course:
    """PUT /courses/{c}/grading (P4-10, P4-17). Changes never regrade (D14); they set grading_changed_at."""
    from app.lms.core import clock

    _, _, load_usable_version = _grading_imports()
    require_course(ctx, A.GRADES_MANAGE, course)
    vid = data.grading_scheme_version_id
    if vid is not None and vid != course.grading_scheme_version_id:
        load_usable_version(db, ctx, course, vid)
    late = data.late_policy.as_json() if data.late_policy is not None else None
    lock_course(db, course)
    before = (course.grading_total_mode, course.grading_scheme_version_id, course.late_policy)
    course.grading_total_mode = data.total_mode
    course.grading_scheme_version_id = vid
    course.late_policy = late
    if (course.grading_total_mode, course.grading_scheme_version_id, course.late_policy) != before:
        course.grading_changed_at = clock.now()
    if course.late_policy != before[2]:  # late submissions computed before this are regrade targets (Q1)
        course.late_policy_changed_at = course.grading_changed_at
    db.commit()
    return course


def create_category(db: Session, ctx: AuthzContext, course: Course, data):
    from app.core.config import settings

    _, GradeCategory, _ = _grading_imports()
    require_course(ctx, A.GRADES_MANAGE, course)
    lock_course(db, course)  # serializes the cap and position allocation per course
    live = db.execute(select(func.count(), func.max(GradeCategory.position)).where(
        GradeCategory.course_id == course.id, GradeCategory.deleted_at.is_(None))).one()
    if live[0] >= settings.GRADE_CATEGORIES_MAX:
        raise ValidationFailed(f"At most {settings.GRADE_CATEGORIES_MAX} categories", code="too_many_categories",
                               details={"max": settings.GRADE_CATEGORIES_MAX})
    cat = GradeCategory(course_id=course.id, title=dict(data.title), weight=data.weight,
                        position=(live[1] or 0) + 1)
    db.add(cat)
    db.commit()
    return cat


def update_category(db: Session, ctx: AuthzContext, course: Course, category_id: uuid.UUID, data):
    grading_repo, _, _ = _grading_imports()
    require_course(ctx, A.GRADES_MANAGE, course)
    cat = grading_repo.load_category(db, course.id, category_id, for_update=True)
    if "title" in data.model_fields_set:
        cat.title = dict(data.title)
    if "weight" in data.model_fields_set:
        cat.weight = data.weight
    db.commit()
    return cat


def delete_category(db: Session, ctx: AuthzContext, course: Course, category_id: uuid.UUID) -> None:
    """Soft delete; refused while a live assessment references the category (409 category_in_use)."""
    from app.lms.assessments.models import Assessment
    from app.lms.core import clock

    grading_repo, _, _ = _grading_imports()
    require_course(ctx, A.GRADES_MANAGE, course)
    cat = grading_repo.load_category(db, course.id, category_id, for_update=True)
    used = db.execute(select(func.count()).select_from(Assessment).where(
        Assessment.course_id == course.id, Assessment.grade_category_id == cat.id,
        Assessment.deleted_at.is_(None))).scalar_one()
    if used:
        raise Conflict("Assessments use this category", code="category_in_use", details={"assessment_count": used})
    cat.deleted_at = clock.now()
    cat.deleted_by_id = ctx.user.id
    db.commit()


def reorder_categories(db: Session, ctx: AuthzContext, course: Course, category_ids: list) -> list:
    grading_repo, _, _ = _grading_imports()
    require_course(ctx, A.GRADES_MANAGE, course)
    lock_course(db, course)
    cats = grading_repo.live_categories(db, course.id)
    if len(category_ids) != len(set(category_ids)) or set(category_ids) != {c.id for c in cats}:
        raise ValidationFailed("category_ids must list every category exactly once", code="order_mismatch")
    by_id = {c.id: c for c in cats}
    for i, cid in enumerate(category_ids, start=1):
        if by_id[cid].position != i:
            by_id[cid].position = i
    db.commit()
    return grading_repo.live_categories(db, course.id)
