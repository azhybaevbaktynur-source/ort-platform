"""Alembic migration tests. Need a throwaway Postgres: set ALEMBIC_TEST_DATABASE_URL (an empty database)."""
import os

import pytest
from sqlalchemy import create_engine, inspect, text

TEST_URL = os.getenv("ALEMBIC_TEST_DATABASE_URL")
if not TEST_URL:
    pytest.skip("ALEMBIC_TEST_DATABASE_URL not set", allow_module_level=True)

# test_up_down_consistency is not imported: 0006_phase5_cutover is one-way (P5-8); see test_up_down_up_to_0005
from pytest_alembic.tests import (  # noqa: E402,F401
    test_model_definitions_match_ddl,
    test_single_head_revision,
    test_upgrade,
)

LAST_REVERSIBLE = "0005_phase4_grading"


@pytest.fixture
def alembic_config():
    from pytest_alembic.config import Config

    return Config(config_options={"file": str(_ini()), "script_location": str(_ini().parent / "alembic")})


def _ini():
    from app.db.migrate import ALEMBIC_INI

    return ALEMBIC_INI


@pytest.fixture
def alembic_engine():
    engine = create_engine(TEST_URL)
    _wipe(engine)
    yield engine
    _wipe(engine)
    engine.dispose()


def _wipe(engine):
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def test_run_migrations_stamps_existing_unversioned_db(alembic_engine):
    """A DB created by create_all (the current production state) is stamped, not re-created."""
    from alembic.script import ScriptDirectory

    from app.db.migrate import _config, run_migrations
    from alembic import command

    # Production state: the baseline schema created without Alembic (no alembic_version table)
    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001_baseline")
        conn.execute(text("DROP TABLE alembic_version"))
        conn.commit()
    assert "alembic_version" not in inspect(alembic_engine).get_table_names()

    assert run_migrations(alembic_engine) is True

    head = ScriptDirectory.from_config(_config(TEST_URL)).get_current_head()
    with alembic_engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == head
    # idempotent
    assert run_migrations(alembic_engine) is True


def test_run_migrations_on_empty_db(alembic_engine):
    from app.db.migrate import run_migrations

    run_migrations(alembic_engine)
    assert "users" in inspect(alembic_engine).get_table_names()


def test_run_migrations_skips_sqlite_by_default(monkeypatch, tmp_path):
    from app.db.migrate import run_migrations

    monkeypatch.delenv("RUN_MIGRATIONS", raising=False)
    eng = create_engine(f"sqlite:///{tmp_path}/x.db")
    assert run_migrations(eng) is False


def test_0002_data_migration_promotes_admins(alembic_engine):
    """role='admin' users become platform admins and approved teachers; students stay untouched."""
    from alembic import command

    from app.db.migrate import _config

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001_baseline")
        conn.commit()
        for uid, role in (("usr_mig_admin", "admin"), ("usr_mig_student", "student")):
            conn.execute(text(
                "INSERT INTO users (id, email, password_hash, role, email_verified, email_code_attempts, "
                "created_at, exams_taken, current_score, starting_score) "
                "VALUES (:id, :email, 'x', :role, true, 0, now(), 0, 0, 0)"
            ), {"id": uid, "email": f"{uid}@test.example", "role": role})
        conn.commit()
        command.upgrade(cfg, LAST_REVERSIBLE)
        conn.commit()
        rows = dict(
            (r[0], (r[1], r[2])) for r in conn.execute(text(
                "SELECT id, is_platform_admin, teacher_status FROM users WHERE id LIKE 'usr_mig_%'"))
        )
        assert rows["usr_mig_admin"] == (True, "approved")
        assert rows["usr_mig_student"] == (False, "none")
        command.downgrade(cfg, "0001_baseline")
        conn.commit()
        assert "courses" not in inspect(conn).get_table_names()
        command.upgrade(cfg, "head")
        conn.commit()
        assert "courses" in inspect(conn).get_table_names()
        rows = dict((r[0], (r[1], r[2])) for r in conn.execute(text(
            "SELECT id, is_platform_admin, teacher_status FROM users WHERE id LIKE 'usr_mig_%'")))
        assert rows["usr_mig_admin"] == (True, "approved")


def test_0003_up_down_up(alembic_engine):
    """Phase 2 tables (with the circular version FKs) create and drop cleanly, twice."""
    from alembic import command

    from app.db.migrate import _config

    phase2 = {"assets", "asset_blobs", "question_banks", "translation_groups", "passages", "passage_versions",
              "bank_questions", "question_versions"}
    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0002_phase1_courses")
        conn.commit()
        assert not phase2 & set(inspect(conn).get_table_names())
        for _ in range(2):
            command.upgrade(cfg, LAST_REVERSIBLE)
            conn.commit()
            assert phase2 <= set(inspect(conn).get_table_names())
            fks = {fk["name"] for fk in inspect(conn).get_foreign_keys("bank_questions")}
            assert {"fk_bank_questions_current_version_id", "fk_bank_questions_imported_version_id"} <= fks
            command.downgrade(cfg, "0002_phase1_courses")
            conn.commit()
            assert not phase2 & set(inspect(conn).get_table_names())
        command.upgrade(cfg, "head")
        conn.commit()


def test_0004_up_down_up(alembic_engine):
    """Phase 3 tables (with the assessments <-> versions FK) create and drop cleanly, twice."""
    from alembic import command

    from app.db.migrate import _config

    phase3 = {"assessments", "assessment_sections", "assessment_items", "assessment_versions", "attempts",
              "attempt_sections", "attempt_items"}
    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0003_phase2_content")
        conn.commit()
        assert not phase3 & set(inspect(conn).get_table_names())
        for _ in range(2):
            command.upgrade(cfg, LAST_REVERSIBLE)
            conn.commit()
            assert phase3 <= set(inspect(conn).get_table_names())
            fks = {fk["name"] for fk in inspect(conn).get_foreign_keys("assessments")}
            assert "fk_assessments_published_version_id" in fks
            assert conn.execute(text(
                "SELECT reloptions FROM pg_class WHERE relname = 'attempt_items'")).scalar() == ["fillfactor=85"]
            idx = {i["name"] for i in inspect(conn).get_indexes("attempts")}
            assert {"uq_attempts_open", "uq_attempts_open_preview", "ix_attempts_open_deadline"} <= idx
            command.downgrade(cfg, "0003_phase2_content")
            conn.commit()
            assert not phase3 & set(inspect(conn).get_table_names())
        command.upgrade(cfg, "head")
        conn.commit()


def test_0005_up_down_up(alembic_engine):
    """Phase 4 tables and columns (with the schemes <-> versions FK) create and drop cleanly: 0004 -> 0005 twice."""
    from alembic import command

    from app.db.migrate import _config

    phase4 = {"grading_schemes", "grading_scheme_versions", "grade_categories", "submissions", "attempt_grades",
              "grade_events", "course_grades"}
    added = {"assessments": {"grading_scheme_version_id", "grade_category_id", "due_at", "grade_release",
                             "omit_from_total", "grading_changed_at"},
             "courses": {"grading_total_mode", "grading_scheme_version_id", "late_policy", "grading_changed_at"}}
    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0004_phase3_assessments")
        conn.commit()
        assert not phase4 & set(inspect(conn).get_table_names())
        for _ in range(2):
            command.upgrade(cfg, "0005_phase4_grading")
            conn.commit()
            assert phase4 <= set(inspect(conn).get_table_names())
            for table, cols in added.items():
                assert cols <= {c["name"] for c in inspect(conn).get_columns(table)}
            fks = {fk["name"] for fk in inspect(conn).get_foreign_keys("grading_schemes")}
            assert "fk_grading_schemes_current_version_id" in fks
            idx = {i["name"] for i in inspect(conn).get_indexes("grading_schemes")}
            assert "uq_grading_schemes_key" in idx
            uqs = {u["name"] for u in inspect(conn).get_unique_constraints("submissions")}
            assert "uq_submissions_enrollment_assessment" in uqs
            command.downgrade(cfg, "0004_phase3_assessments")
            conn.commit()
            assert not phase4 & set(inspect(conn).get_table_names())
            for table, cols in added.items():
                assert not cols & {c["name"] for c in inspect(conn).get_columns(table)}
        command.upgrade(cfg, "head")
        conn.commit()


def test_0005_backfill_and_guards_on_pg(alembic_engine):
    """S2: pre-Phase-4 counted attempts get a stale placeholder submission; S7: the append-only / immutable
    triggers exist after upgrade and are gone after downgrade; Q1: courses.late_policy_changed_at."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0005_data import check_backfill, seed_0004

    def triggers(conn):
        return set(conn.execute(text(
            "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgname LIKE 'trg_grad%'")).scalars())

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0004_phase3_assessments")
        conn.commit()
        # FK checks off (session-wide) for the minimal seed: its parents (courses, users, ...) do not exist
        conn.execute(text("SET session_replication_role = replica"))
        conn.commit()
        seeded = seed_0004(conn)
        conn.commit()
        command.upgrade(cfg, "0005_phase4_grading")
        conn.commit()
        check_backfill(conn, seeded)
        assert triggers(conn) == {"trg_grade_events_append_only", "trg_grading_scheme_versions_immutable"}
        assert "late_policy_changed_at" in {c["name"] for c in inspect(conn).get_columns("courses")}
        command.downgrade(cfg, "0004_phase3_assessments")
        conn.commit()
        assert triggers(conn) == set()
        assert conn.execute(text("SELECT count(*) FROM pg_proc WHERE proname = 'lms_grading_immutable'")).scalar() == 0
        command.upgrade(cfg, "head")
        conn.commit()
        check_backfill(conn, seeded)
        conn.execute(text("SET session_replication_role = DEFAULT"))
        conn.commit()


def test_up_down_up_to_0005(alembic_engine):
    """Replaces pytest-alembic's test_up_down_consistency (it would downgrade through the one-way 0006):
    0001 -> 0005 -> 0001 -> head."""
    from alembic import command

    from app.db.migrate import _config

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001_baseline")
        conn.commit()
        command.upgrade(cfg, LAST_REVERSIBLE)
        conn.commit()
        assert {"courses", "assessments", "submissions"} <= set(inspect(conn).get_table_names())
        command.downgrade(cfg, "0001_baseline")
        conn.commit()
        assert "courses" not in set(inspect(conn).get_table_names())
        command.upgrade(cfg, "head")
        conn.commit()
        names = set(inspect(conn).get_table_names())
        assert "legacy_ort_export" in names and "exam_sets" not in names


def test_0006_export_and_drop_on_pg(alembic_engine):
    """P5-1/P5-2 on PostgreSQL: the export (payload order, sources, images), the admin promote, the drops and the
    users column drops; legacy_ort_export columns are JSONB."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0006_data import check_0006, seed_0005

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, LAST_REVERSIBLE)
        conn.commit()
        seed_0005(conn)
        conn.commit()
        command.upgrade(cfg, "0006_phase5_cutover")
        conn.commit()
        check_0006(conn)
        types = dict(conn.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'legacy_ort_export'")).all())
        assert types["payload"] == "jsonb" and types["result"] == "jsonb" and types["sections"] == "jsonb"
        assert types["exported_at"] == "timestamp with time zone"
        fks = {fk["name"] for fk in inspect(conn).get_foreign_keys("users")}
        assert "fk_users_disabled_by_id_users" in fks
        command.upgrade(cfg, "head")
        conn.commit()


def test_0006_export_without_question_sources_on_pg(alembic_engine):
    """No question_sources table: exam sets and questions in no set are still exported (one row per language)."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0006_data import check_without_sources, seed_0005

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, LAST_REVERSIBLE)
        conn.commit()
        seed_0005(conn)
        conn.execute(text("DROP TABLE question_sources"))
        conn.commit()
        command.upgrade(cfg, "0006_phase5_cutover")
        conn.commit()
        check_without_sources(conn)
        assert "exam_sets" not in inspect(conn).get_table_names()


def test_0006_downgrade_refused(alembic_engine):
    from alembic import command

    from app.db.migrate import _config

    cfg = _config(TEST_URL)
    with alembic_engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0006_phase5_cutover")
        conn.commit()
        with pytest.raises(NotImplementedError, match="one-way"):
            command.downgrade(cfg, LAST_REVERSIBLE)
        conn.rollback()
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0006_phase5_cutover"
        assert "legacy_ort_export" in inspect(conn).get_table_names()


def test_0033_exam_family_backfill_on_pg(alembic_engine):
    """Step 3a S1 (STUDENT_IA_DESIGN 6.1): on the production-like fixture (migrated through 0032) the ORT template
    courses get `ort`, a course linked to an ORT course takes its family, a teacher course (and one linked to a
    teacher course) stays null; subjects stay null; the index exists. Down: both columns and the index are gone, the
    courses stay; up again: the same backfill."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0008 import ADMIN_COURSE, NOBODY_COURSE, ORT_KY, ORT_RU, OTHER_COURSE
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    ids = {k: str(v) for k, v in zip("abcde", (ORT_KY, ORT_RU, OTHER_COURSE, ADMIN_COURSE, NOBODY_COURSE))}

    def families(conn) -> dict:
        return {str(r[0]): (r[1], r[2]) for r in conn.execute(text(
            "SELECT id, exam_family, subject FROM courses WHERE id IN (:a, :b, :c, :d, :e)"), ids)}

    expected = {str(ORT_KY): ("ort", None), str(ORT_RU): ("ort", None), str(OTHER_COURSE): ("ort", None),
                str(ADMIN_COURSE): (None, None), str(NOBODY_COURSE): (None, None)}
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0032_teacher_notice_dismissed")
        assert {r[0] for r in conn.execute(text("SELECT template_key FROM courses WHERE id IN (:a, :b)"),
                                           {"a": ids["a"], "b": ids["b"]})} == {"ort"}
        link = text("UPDATE courses SET exam_course_id = :p WHERE id = :c")
        conn.execute(link, {"p": str(ORT_RU), "c": str(OTHER_COURSE)})      # a lesson course of an ORT course
        conn.execute(link, {"p": str(NOBODY_COURSE), "c": str(ADMIN_COURSE)})  # linked to a teacher course
        conn.commit()
        total = conn.execute(text("SELECT count(*) FROM courses")).scalar()
        _upgrade(cfg, conn, "0033_course_exam_family")
        assert families(conn) == expected
        # nothing else got a family: only the ORT courses and the course linked to one
        assert conn.execute(text("SELECT count(*) FROM courses WHERE exam_family IS NOT NULL")).scalar() == 3
        insp = inspect(conn)
        cols = {c["name"]: c for c in insp.get_columns("courses")}
        assert cols["exam_family"]["nullable"] and cols["subject"]["nullable"]
        assert cols["exam_family"]["type"].length == 16 and cols["subject"]["type"].length == 32
        idx = {i["name"]: i["column_names"] for i in insp.get_indexes("courses")}
        assert idx["ix_courses_exam_family_subject"] == ["exam_family", "subject"]
        command.downgrade(cfg, "0032_teacher_notice_dismissed")
        conn.commit()
        insp = inspect(conn)
        assert not {"exam_family", "subject"} & {c["name"] for c in insp.get_columns("courses")}
        assert "ix_courses_exam_family_subject" not in {i["name"] for i in insp.get_indexes("courses")}
        assert conn.execute(text("SELECT count(*) FROM courses")).scalar() == total
        _upgrade(cfg, conn, "0033_course_exam_family")
        assert families(conn) == expected
    engine.dispose()


def test_0034_course_listing_backfill_on_pg(alembic_engine):
    """Step 3b S1 (CATALOG_AND_TEACHERS_DESIGN 4.1): on the production-like fixture (migrated through 0033) a course
    unlisted by the admin becomes `blocked` (decided then), the platform tree's catalog courses `listed` (decided at
    `published_at`, draft or not), a published catalog teacher course `pending` (requested at `published_at`), a draft
    catalog teacher course and a private course stay `off`; `unlisted_by_admin_at` is gone. Down: it comes back from
    `blocked`, `listed` / `pending` keep link access; up again: the same states."""
    import uuid
    from datetime import datetime, timezone

    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0008 import ADMIN_COURSE, NOBODY_COURSE, ORT_KY, ORT_RU, OTHER_COURSE
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    draft_teacher = uuid.UUID("00000000-0000-4000-8000-0000000003b1")
    pub = datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc)
    blocked_at = datetime(2026, 11, 6, 9, 30, tzinfo=timezone.utc)
    ids = {k: str(v) for k, v in zip("abcdef", (ORT_KY, ORT_RU, OTHER_COURSE, NOBODY_COURSE, ADMIN_COURSE,
                                                 draft_teacher))}

    def states(conn) -> dict:
        return {str(r[0]): tuple(r[1:]) for r in conn.execute(text(
            "SELECT id, listing, listing_requested_at, listing_decided_at, visibility FROM courses "
            "WHERE id IN (:a, :b, :c, :d, :e, :f)"), ids)}

    expected = {
        str(ORT_KY): ("listed", None, pub, "catalog"),          # platform, published
        str(ORT_RU): ("listed", None, None, "catalog"),         # platform, draft: listed, no published_at
        str(OTHER_COURSE): ("pending", pub, None, "catalog"),   # teacher course in the catalog today (D2)
        str(NOBODY_COURSE): ("blocked", None, blocked_at, "private"),  # unlisted by the admin
        str(ADMIN_COURSE): ("off", None, None, "private"),      # private platform course
        str(draft_teacher): ("off", None, None, "catalog"),     # draft teacher course with link access
    }
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0033_course_exam_family")
        upd = text("UPDATE courses SET status = :s, visibility = :v, published_at = :p, unlisted_by_admin_at = :u "
                   "WHERE id = :id")
        for cid, s, v, p, u in ((ORT_KY, "published", "catalog", pub, None), (ORT_RU, "draft", "catalog", None, None),
                                (OTHER_COURSE, "published", "catalog", pub, None),
                                (NOBODY_COURSE, "published", "private", pub, blocked_at),
                                (ADMIN_COURSE, "published", "private", pub, None)):
            conn.execute(upd, {"id": str(cid), "s": s, "v": v, "p": p, "u": u})
        conn.execute(text("CREATE TEMP TABLE c3b1 AS SELECT * FROM courses WHERE id = :o"), {"o": str(OTHER_COURSE)})
        conn.execute(text("UPDATE c3b1 SET id = :n, join_code = 'DRAFT3B1', status = 'draft', published_at = NULL"),
                     {"n": str(draft_teacher)})
        conn.execute(text("INSERT INTO courses SELECT * FROM c3b1"))
        conn.execute(text("DROP TABLE c3b1"))
        conn.commit()
        total = conn.execute(text("SELECT count(*) FROM courses")).scalar()
        _upgrade(cfg, conn, "0034_course_listing")
        assert states(conn) == expected
        assert conn.execute(text("SELECT count(*) FROM courses WHERE listing <> 'off'")).scalar() == 4
        insp = inspect(conn)
        cols = {c["name"]: c for c in insp.get_columns("courses")}
        assert "unlisted_by_admin_at" not in cols and not cols["listing"]["nullable"]
        assert cols["listing_note"]["type"].length == 500
        idx = {i["name"]: i["column_names"] for i in insp.get_indexes("courses")}
        assert idx["ix_courses_listing_published_at"] == ["listing", "published_at"]
        with pytest.raises(Exception):
            conn.execute(text("UPDATE courses SET listing = 'maybe' WHERE id = :a"), {"a": ids["a"]})
        conn.rollback()
        command.downgrade(cfg, "0033_course_exam_family")
        conn.commit()
        rows = {str(r[0]): (r[1], r[2]) for r in conn.execute(text(
            "SELECT id, visibility, unlisted_by_admin_at FROM courses WHERE id IN (:a, :b, :c, :d, :e, :f)"), ids)}
        assert rows[str(NOBODY_COURSE)] == ("private", blocked_at)
        assert rows[str(OTHER_COURSE)] == ("catalog", None) and rows[str(ORT_KY)] == ("catalog", None)
        assert "listing" not in {c["name"] for c in inspect(conn).get_columns("courses")}
        assert conn.execute(text("SELECT count(*) FROM courses")).scalar() == total
        _upgrade(cfg, conn, "0034_course_listing")
        assert states(conn) == expected
    engine.dispose()


def test_0035_assessment_placement_on_pg(alembic_engine):
    """LESSON_COURSE_REQUESTS C1: every existing assessment becomes `tests` (server default, NOT NULL); the checks
    refuse an unknown value and a lesson preset / practice quiz; down drops the column, up again restores it."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0034_course_listing")
        n = conn.execute(text("SELECT count(*) FROM assessments")).scalar()
        _upgrade(cfg, conn, "0035_assessment_placement")
        col = {c["name"]: c for c in inspect(conn).get_columns("assessments")}["placement"]
        assert not col["nullable"] and col["type"].length == 16
        assert conn.execute(text("SELECT count(*) FROM assessments WHERE placement = 'tests'")).scalar() == n
        if n:
            for sql in ("UPDATE assessments SET placement = 'maybe'",
                        "UPDATE assessments SET placement = 'lesson', is_practice = true, preset = 'none'"):
                with pytest.raises(Exception):
                    conn.execute(text(sql))
                conn.rollback()
        command.downgrade(cfg, "0034_course_listing")
        conn.commit()
        assert "placement" not in {c["name"] for c in inspect(conn).get_columns("assessments")}
        _upgrade(cfg, conn, "0035_assessment_placement")
        assert conn.execute(text("SELECT count(*) FROM assessments WHERE placement = 'tests'")).scalar() == n
    engine.dispose()


def test_0036_course_videos_on_pg(alembic_engine):
    """LESSON_VIDEOS V1: `course_videos` and `module_items.video_id` are added; existing items are untouched and the
    widened checks accept them; the kind check knows `video` and a video item needs its `video_id`; down drops both,
    up again restores them."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0035_assessment_placement")
        n = conn.execute(text("SELECT count(*) FROM module_items")).scalar()
        _upgrade(cfg, conn, "0036_course_videos")
        assert "course_videos" in inspect(conn).get_table_names()
        col = {c["name"]: c for c in inspect(conn).get_columns("module_items")}["video_id"]
        assert col["nullable"]
        assert conn.execute(text("SELECT count(*) FROM module_items WHERE video_id IS NULL")).scalar() == n
        defs = dict(conn.execute(text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid = 'module_items'::regclass "
            "AND contype = 'c'")).all())
        assert "'video'" in defs["ck_module_items_kind_valid"]
        assert "video_id IS NOT NULL" in defs["ck_module_items_item_target_matches_kind"]
        uq = {i["name"]: i for i in inspect(conn).get_indexes("course_videos")}["uq_course_videos_course_sha_live"]
        assert uq["unique"]
        command.downgrade(cfg, "0035_assessment_placement")
        conn.commit()
        assert "course_videos" not in inspect(conn).get_table_names()
        assert "video_id" not in {c["name"] for c in inspect(conn).get_columns("module_items")}
        _upgrade(cfg, conn, "0036_course_videos")
        assert "course_videos" in inspect(conn).get_table_names()
    engine.dispose()


def test_0045_assessment_code_backfill_on_pg(alembic_engine):
    """Session A4: `assessments.code` is added; the single sourced bank of a test gives its code (a pick item here),
    then an «ОРТ: <code>» title does; a code goes to one row only, live rows first (the deleted twin stays null);
    the format check and the live unique index refuse bad and duplicate codes; down drops the column, up again
    repeats the backfill."""
    from alembic import command

    from app.db.migrate import _config
    from tests.test_migration_0014 import _migrate
    from tests.test_migration_0015 import _upgrade

    live_sourced, live_titled, deleted_titled = (f"00000000-0000-4000-9000-00000000000{i}" for i in (1, 2, 3))
    engine = _migrate(TEST_URL)[0]
    cfg = _config(TEST_URL)

    def codes(conn) -> dict:
        return {str(r[0]): r[1] for r in conn.execute(text("SELECT id, code FROM assessments"))}

    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        _upgrade(cfg, conn, "0044_email_canonical")
        bank = conn.execute(text("SELECT id FROM question_banks WHERE source_id = 'ort_ru_main'")).scalar_one()
        sec = "00000000-0000-4000-9100-000000000001"
        conn.execute(text("INSERT INTO assessment_sections (id, created_at, updated_at, assessment_id, position, rules) "
                          "VALUES (:id, now(), now(), :a, 1, '{}')"), {"id": sec, "a": live_sourced})
        conn.execute(text("INSERT INTO assessment_items (id, created_at, updated_at, assessment_id, section_id, "
                          "position, kind, pick_bank_id, pick_count) VALUES "
                          "('00000000-0000-4000-9200-000000000001', now(), now(), :a, :s, 1, 'pick', :b, 2)"),
                     {"a": live_sourced, "s": sec, "b": bank})
        conn.execute(text("UPDATE assessments SET title = CAST(:t AS jsonb) WHERE id IN (:x, :y)"),
                     {"t": '{"ru": "ОРТ: ort_legacy_7"}', "x": live_titled, "y": deleted_titled})
        conn.commit()
        _upgrade(cfg, conn, "0045_assessment_code")
        expected = {live_sourced: "ort_ru_main", live_titled: "ort_legacy_7", deleted_titled: None}
        assert codes(conn) == expected
        for sql in (f"UPDATE assessments SET code = 'Bad Code' WHERE id = '{live_sourced}'",
                    f"UPDATE assessments SET code = 'ort_legacy_7' WHERE id = '{live_sourced}'"):
            with pytest.raises(Exception):
                conn.execute(text(sql))
            conn.rollback()
        # a soft-deleted row may repeat a live code
        conn.execute(text(f"UPDATE assessments SET code = 'ort_legacy_7' WHERE id = '{deleted_titled}'"))
        conn.rollback()
        idx = {i["name"]: i for i in inspect(conn).get_indexes("assessments")}
        assert idx["uq_assessments_code_live"]["unique"] and "ix_assessments_code_lower" in idx
        command.downgrade(cfg, "0044_email_canonical")
        conn.commit()
        assert "code" not in {c["name"] for c in inspect(conn).get_columns("assessments")}
        _upgrade(cfg, conn, "0045_assessment_code")
        assert codes(conn) == expected
    engine.dispose()
