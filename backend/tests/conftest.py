import os

# Environment variables win over backend/.env: never send real email or run in production mode from tests
os.environ.setdefault("ENVIRONMENT", "development")
# Pin DEBUG off whatever backend/.env says: tests must see real 401s
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("EMAIL_PROVIDER", "console")
# backend/.env may hold real R2 credentials and LMS_STORAGE_DRIVER=r2: tests never talk to the real bucket
# (driver tests monkeypatch settings or stub boto3)
os.environ["LMS_STORAGE_DRIVER"] = "db"
# Test clients send `X-Forwarded-For: <client>, <proxy>` and each test sets the enforcement switch it needs
os.environ["RATE_LIMIT_PROXY_HOPS"] = "2"
os.environ["RATE_LIMIT_IP_ENFORCE"] = "false"
# S1 admin security: the seeded admin has no two-step login; tests/lms/test_admin_mfa.py turns the requirement on
os.environ["ADMIN_MFA_REQUIRED"] = "false"
for _r2_var in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_PUBLIC_BASE_URL", "R2_PRIVATE_BUCKET"):
    os.environ[_r2_var] = ""
# I5a infrastructure panel: no provider token from backend/.env reaches a test (every card is "not connected" unless a
# test sets a fake key and a mock transport)
for _infra_var in ("NEON_API_KEY", "RENDER_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID",
                   "BACKUP_B2_KEY_ID", "BACKUP_B2_APPLICATION_KEY", "GITHUB_API_TOKEN", "SENTRY_API_TOKEN",
                   "BREVO_PANEL_API_KEY", "FINIK_BASE_URL", "FINIK_API_KEY", "FINIK_ACCOUNT_ID", "FINIK_PRIVATE_KEY",
                   "FINIK_WEBHOOK_PUBLIC_KEY", "FINIK_WEBHOOK_URL"):
    os.environ[_infra_var] = ""

from app.core.config import settings as _settings
from tests.dev_data_guard import check_or_exit

# Never run against backend/test.db, backend/data/ or a remote database: the fixtures below delete rows
check_or_exit({"LOCAL_UPLOAD_DIR": _settings.LOCAL_UPLOAD_DIR, "LMS_LOCAL_STORAGE_DIR": _settings.LMS_LOCAL_STORAGE_DIR})

from pathlib import Path

import pytest

from app.db.init_db import init_db
from app.services import email_queue
from tests.auth_helpers import ensure_test_accounts

email_queue.RETRY_DELAY_SECONDS = 0  # Z2: the one retry of a failed email does not pause the suite


@pytest.fixture(autouse=True)
def reset_db():
    """Make sure the SQL schema exists and the two test accounts are present before each test."""
    init_db()
    ensure_test_accounts()
    yield


_LMS_TESTS_DIR = Path(__file__).resolve().parent / "lms"


@pytest.fixture(autouse=True)
def clean_lms_tables(request, reset_db):
    """LMS tests (tests/lms/**) start from a clean LMS state (`tests.lms.isolation.reset_lms_state`).

    Defined here, not in tests/lms/conftest.py: with interleaved command-line paths
    (`tests/lms/a.py tests/b.py tests/lms/c.py`) pytest creates a second `tests/lms` package node that does not
    see the fixtures of the already-imported tests/lms conftest, so `c.py` used to run without this fixture
    (no table cleanup, no system grading schemes after a drop/create, stale version cache)."""
    if _LMS_TESTS_DIR in Path(str(request.node.path)).resolve().parents:
        from tests.lms.isolation import reset_lms_state

        reset_lms_state()
    yield
