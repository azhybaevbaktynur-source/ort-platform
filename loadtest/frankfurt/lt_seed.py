"""Frankfurt load test, seed step: synthetic data only (docs/designs/frankfurt-loadtest-plan.md section 4).

  run_frankfurt.sh seed <students>          # cwd: backend (the wrapper does it); env: API_ORIGIN, LT_DATABASE_URL

Creates, in the load-test database only (lt_common.guard refuses anything else):
  * one approved teacher lt_teacher@loadtest.example and <students> students lt_00001@loadtest.example ... with
    email_verified = true, so a real sign-in works and sends no email;
  * one published ORT-template course (ru) with every student enrolled;
  * the 150-question bank of tests/fixtures/bundles/tsoomo19.zip, imported through the API as the teacher (the
    images land in the load-test database: the temporary service uses LMS_STORAGE_DRIVER=db, never R2).
Passwords are random per seed (secrets.token_urlsafe), hashed with the app's own bcrypt cost, and kept only in the
load-test database (lt_meta) and in LT_STATE (a file outside the repository). Idempotent: an existing seed with
enough students is reused; a smaller one is topped up.
"""
import json
import os
import secrets
import sys
import time
import uuid

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import httpx  # noqa: E402

import lt_common as C  # noqa: E402


def _students(n_from: int, n_to: int, pw_hash: str, course_id: str, now):
    users, enrs = [], []
    for i in range(n_from, n_to):
        uid = f"usr_lt{uuid.uuid4().hex[:10]}"
        users.append(dict(id=uid, email=f"lt_{i + 1:05d}@{C.EMAIL_DOMAIN}", password_hash=pw_hash,
                          display_name=f"LT {i + 1:05d}", email_verified=True, teacher_status="none",
                          is_platform_admin=False))
        enrs.append(dict(id=uuid.uuid4(), course_id=course_id, user_id=uid, role="student", state="active",
                         source="staff_add", activated_at=now, created_at=now, updated_at=now))
    return users, enrs


def seed(n: int) -> dict:
    os.environ["DATABASE_URL"] = C.db_url()
    os.environ.setdefault("LMS_STORAGE_DRIVER", "db")
    info = C.guard(need_api=True)
    C.ensure_tables()
    from sqlalchemy import insert

    from app.core.security import hash_password
    from app.db.session import SessionLocal
    from app.lms.core.models import utcnow
    from app.lms.enrollments.models import Enrollment
    from app.models.user import User
    from tests.lms.factories import make_course, make_user

    t0 = time.time()
    st = C.meta_get("state")
    db = SessionLocal()
    if st is None:
        teacher_pw, student_pw = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        teacher = make_user(db, teacher_status="approved", email=f"lt_teacher@{C.EMAIL_DOMAIN}",
                            display_name="LT teacher")
        teacher.password_hash = hash_password(teacher_pw)
        db.commit()
        course = make_course(db, teacher, status="published", title={"ru": "Нагрузочный тест (Франкфурт)"},
                             languages=["ru"], default_language="ru", template_key="ort", template_version=1)
        db.commit()
        st = {"course_id": str(course.id), "teacher_id": teacher.id, "teacher_email": teacher.email,
              "teacher_password": teacher_pw, "student_password": student_pw, "student_hash": hash_password(student_pw),
              "students": [], "emails": [], "bank_id": None}
        C.meta_set("state", st)  # from here on the handshake works
    have = len(st["students"])
    if have < n:
        now = utcnow()
        users, enrs = _students(have, n, st["student_hash"], st["course_id"], now)
        for k in range(0, len(users), 1000):
            db.execute(insert(User), users[k:k + 1000])
            db.execute(insert(Enrollment), enrs[k:k + 1000])
            db.commit()
        st["students"] += [u["id"] for u in users]
        st["emails"] += [u["email"] for u in users]
        C.meta_set("state", st)
    db.close()
    if not st["bank_id"]:
        hs = C.handshake()
        bundle = os.path.join(os.getcwd(), "tests", "fixtures", "bundles", "tsoomo19.zip")
        with open(bundle, "rb") as f:
            r = httpx.post(f"{C.api_origin()}/api/v1/courses/{st['course_id']}/imports", timeout=300,
                           headers={"Authorization": f"Bearer {hs['teacher_token']}"},
                           files={"file": ("tsoomo19.zip", f.read(), "application/octet-stream")},
                           data={"language": "ru", "exam_type": "full_main"})
        if r.status_code >= 300:
            sys.exit(f"bundle import failed: {r.status_code} {r.text[:500]}")
        st["bank_id"] = r.json()["banks"][0]["bank_id"]
        C.meta_set("state", st)
    path = os.environ.get("LT_STATE")
    if path:
        json.dump(st, open(path, "w"))
    out = {"students": len(st["students"]), "added": len(st["students"]) - have, "course_id": st["course_id"],
           "bank_id": st["bank_id"], "seconds": round(time.time() - t0, 1), "guard": info}
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    seed(int(sys.argv[1]))
