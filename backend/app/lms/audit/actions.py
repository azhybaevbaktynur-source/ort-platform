"""Registry of every action the admin audit log records (admin review 2026-12 #1).

Each action needs a label in en/ky/ru under `platformAdmin.auditActions.<action with "." replaced by "_">`.
`tests/lms/test_audit_actions.py` reads every `audit.record(...)` call site (and the helpers that pass an action
through) and fails when an action is missing here or a label is missing in one of the three dictionaries. A new
audited action: add it here, then add the three labels.
"""
from __future__ import annotations

AUDIT_ACTIONS: frozenset[str] = frozenset({
    # paid access: gift-code batches, codes, passes, settings
    "access.batch_create", "access.batch_export", "access.batch_revoke", "access.code_given", "access.code_reveal",
    "access.grant", "access.pass_revoke", "access.practice_free_set", "access.pro_cancel", "access.redeem",
    "access.settings_update", "access.tier_set",
    "access.payment", "access.payment_review",  # Finik QR payments: a paid payment's pass; a signed one to check
    # accommodations and per-assignment overrides
    "accommodation_set", "accommodation_cleared", "override_set", "override_cleared",
    # exam templates and assessments
    "assessment.from_template", "assessment.structure_unlock",
    "assessment.rescore",  # R6a: submitted attempts rescored after a key / points fix (counts only)
    "exam_template.create", "exam_template.update", "exam_template.save_as", "exam_template.publish",
    "exam_template.archive", "exam_template.lock", "exam_template.unlock", "exam_template.promote",
    "exam_template.sandbox_create", "exam_template.preview",
    # sign-in with Google and two-step login
    "auth.identity.linked", "auth.identity.refused", "auth.identity.signup",
    "mfa.enable", "mfa.recovery_code.used", "mfa.recovery_codes.regenerate",
    # shared banks
    "bank.copied", "bank.shared", "bank.unshared",
    # courses and the catalog
    "course.application_approved", "course.application_rejected", "course.cover_cleared", "course.cover_set",
    "course.delete", "course.restore", "course.transfer_ownership", "course.roster.view",
    "course.listing.approve", "course.listing.decline", "course.listing.request", "course.listing.revoke_off",
    "course.listing.withdraw", "course.relist", "course.unlist", "course.template_lock", "course.template_unlock",
    "module.reapply",
    "course.merge_lesson",  # one course per exam S2: scripts/merge_lesson_course.py (counts only)
    # invitations
    "invitation_created", "invitation_resent", "invitation_revoked", "invitation_accepted",
    # organizations
    "organization.create", "organization.update", "organization.suspend", "organization.resume",
    "organization.settings_update", "organization.member.add", "organization.member.remove",
    "organization.course.create", "organization.template.grant", "organization.template.revoke",
    "org.course_moved", "org.department_created", "org.department_updated", "org.department_deleted",
    "org.roster_import_applied", "org_admin_joined_course",
    # platform operations
    "features.exam_space_update",  # Exam space E1/E5 (flag removed in one course per exam S3): historical rows only
    "features.diagnostic_update", "features.payments_update",  # E5: the diagnostic rollout mode and allow-list (gate override audited)
    "infra.refresh", "maintenance.run", "practice_retention.sweep", "practice_retention.swept", "storage.smoke",
    "storage.test_student_sweep", "student_view.enter", "student_view.reset",
    # platform announcements (admin review #14)
    "platform_announcement.create", "platform_announcement.update", "platform_announcement.archive",
    "platform_announcement.email_start", "platform_announcement.email_cancel",
    # exam profile topics (G2, COURSE_GENERALITY_AUDIT 4.3)
    "taxonomy.topic_create", "taxonomy.topic_update", "taxonomy.topic_archive", "taxonomy.topic_restore",
    "taxonomy.topic_import", "taxonomy.topic_backfill",  # D1: the set-based topic_id backfill (applied runs)
    "diagnostic.gate_update",  # D1: the owner-journey check of the diagnostic go-live gate (DIAGNOSTIC C.11)
    # privacy
    "privacy.age_band_corrected", "privacy.delete_executed", "privacy.request_rejected",
    # teachers and accounts
    "teacher_request.approve", "teacher_request.reject", "user.teacher_status.set",
    "user.disable", "user.enable", "user.end_sessions", "user.password_reset_sent",
    "user.platform_admin.grant", "user.platform_admin.revoke",
    "user.email_change.requested", "user.email_change.cancelled", "user.email_changed",
    "user.enrollment.add", "user.enrollment.remove",  # admin fix round #9: the person page's «Курсы»
})


def label_key(action: str) -> str:
    """The i18n key under `platformAdmin.auditActions` (the viewer replaces every "." with "_")."""
    return action.replace(".", "_")
