"""Route policies for /platform routes owned by S2 (users, teacher requests, audit)."""
_P = "/api/v1/platform"
PLATFORM_POLICIES: dict[tuple[str, str], str] = {
    ("GET", f"{_P}/summary"): "platform_admin",
    ("GET", f"{_P}/overview"): "platform_admin",  # FB8-5 S4: counts only, cached 60 s per process
    ("GET", f"{_P}/teacher-requests"): "platform_admin",
    ("POST", f"{_P}/teacher-requests/{{request_id}}/approve"): "platform_admin",
    ("POST", f"{_P}/teacher-requests/{{request_id}}/reject"): "platform_admin",
    ("GET", f"{_P}/teachers"): "platform_admin",  # step 3b S3: Admin → Преподаватели (five statements per page)
    ("GET", f"{_P}/users"): "platform_admin",
    ("GET", f"{_P}/users/{{user_id}}"): "platform_admin",
    ("POST", f"{_P}/users/{{user_id}}/teacher-status"): "platform_admin",
    ("POST", f"{_P}/users/{{user_id}}/disable"): "platform_admin",
    ("POST", f"{_P}/users/{{user_id}}/enable"): "platform_admin",
    ("GET", f"{_P}/audit-log"): "platform_admin",
    # --- S1 admin security ---
    ("POST", f"{_P}/users/{{user_id}}/platform-admin"): "platform_admin",  # + acting admin's current code; audited
    ("POST", f"{_P}/users/{{user_id}}/end-sessions"): "platform_admin",  # audited
    ("GET", f"{_P}/health"): "platform_admin",  # database, migrations, email and storage configuration
    # --- S4 person page ---
    ("GET", f"{_P}/users/{{user_id}}/attempts"): "platform_admin",  # status only: never answers, scores or grades
    ("POST", f"{_P}/users/{{user_id}}/password-reset"): "platform_admin",  # reason; audited
    ("POST", f"{_P}/users/{{user_id}}/email-change"): "platform_admin",  # reason; link to the new address; audited
    ("POST", f"{_P}/users/{{user_id}}/email-change/cancel"): "platform_admin",  # reason; audited
    # --- admin fix round #9/#10 ---
    ("GET", f"{_P}/audit-log/actions"): "platform_admin",  # the action filter's list
    ("GET", f"{_P}/users/{{user_id}}/enrollments"): "platform_admin",  # the person's courses, paginated
    ("POST", f"{_P}/users/{{user_id}}/enrollments"): "platform_admin",  # add as a student; enrollment rules; audited
    ("POST", f"{_P}/users/{{user_id}}/enrollments/{{enrollment_id}}/remove"): "platform_admin",  # audited
}
