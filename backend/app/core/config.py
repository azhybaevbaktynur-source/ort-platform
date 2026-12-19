import json
from datetime import datetime
from typing import Annotated, List, Optional, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "BilimSpace"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # CORS & Allowed Origins. NoDecode: the env value reaches the validator as raw text, so both
    # "https://a.app,https://b.app" and '["https://a.app"]' work (otherwise only JSON would parse).
    ALLOWED_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    BACKEND_CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    @field_validator("ALLOWED_ORIGINS", "BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            v = json.loads(v) if v.strip().startswith("[") else v.split(",")
        if isinstance(v, list):
            return [str(i).strip() for i in v if str(i).strip()]
        return v

    # Relational Database (SQLite for local dev, swappable to PostgreSQL on Render)
    DATABASE_URL: str = "sqlite:///./test.db"

    # Local blob directory (tests/dev); LMS_STORAGE_DRIVER below picks the real driver
    LOCAL_UPLOAD_DIR: str = ""  # Overrides backend/data/uploads (used by tests to keep dev uploads clean)

    # JWT Authentication
    SECRET_KEY: str = "ort_secret_jwt_key_2026_super_secure_academic_prep"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 3  # 3 days, rolling: POST /auth/refresh (PHASE_11_DESIGN 5.2)

    # Number of trusted proxies appending to X-Forwarded-For; 0 = ignore the header. Not verified yet: the browser calls
    # Render directly, so 2 is probably wrong. docs/runbooks/IP_CHAIN.md finds the real value.
    RATE_LIMIT_PROXY_HOPS: int = 3
    # IP-keyed rate-limit rules count and log but never deny until the proxy chain is verified (IP_CHAIN.md; kill switch).
    RATE_LIMIT_IP_ENFORCE: bool = True

    # --- Phase 2: files and content library (docs/archive/2026-10-22_PHASE_2_DESIGN.md) ---
    # Blob storage driver: "local" (tests/dev), "db" (asset_blobs table, production until R2), "r2".
    LMS_STORAGE_DRIVER: str = "db"
    LMS_LOCAL_STORAGE_DIR: str = ""  # empty = {LOCAL_UPLOAD_DIR}/lms
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET: str = "ort-lms-media"
    R2_PRIVATE_BUCKET: str = ""  # private (priv/) blobs; empty = private uploads rejected on the r2 driver
    R2_PUBLIC_BASE_URL: str = ""  # CDN base for public images; empty = served by /api/v1/media
    MEDIA_BASE_URL: str = "/api/v1/media"
    MEDIA_CACHE_BYTES: int = 64 * 1024 * 1024
    # Images (P2-4, P2-6)
    ASSET_MAX_UPLOAD_BYTES: int = 2 * 1024 * 1024
    ASSET_MAX_BUNDLE_IMAGE_BYTES: int = 10 * 1024 * 1024
    ASSET_MAX_PIXELS: int = 12_000_000
    ASSET_MAX_SIDE: int = 1600
    ASSET_MAX_STORED_BYTES: int = 2 * 1024 * 1024
    ASSET_QUOTA_BYTES_PER_USER: int = 200 * 1024 * 1024
    ASSET_DB_MAX_TOTAL_BYTES: int = 300 * 1024 * 1024
    ASSET_UPLOAD_RATE_PER_HOUR: int = 300
    # Import limits (P2-22)
    IMPORT_MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024
    IMPORT_MAX_UNCOMPRESSED_BYTES: int = 150 * 1024 * 1024
    IMPORT_MAX_ZIP_ENTRIES: int = 5000
    IMPORT_MAX_ROWS: int = 5000
    IMPORT_MAX_IMAGES: int = 1000
    IMPORT_MAX_CSV_BYTES: int = 32 * 1024 * 1024
    IMPORT_MAX_MANIFEST_BYTES: int = 5 * 1024 * 1024
    IMPORT_MAX_ISSUES: int = 200
    IMPORT_MAX_CONCURRENT: int = 1
    ASSET_ORPHAN_MIN_AGE_SECONDS: int = 3600
    ASSET_ORPHAN_SWEEP_INTERVAL_SECONDS: int = 3600
    CONTENT_IMPORT_RATE_PER_HOUR: int = 60

    # --- Phase 3: assessments and attempts (docs/archive/2026-10-22_PHASE_3_DESIGN.md) ---
    # Grace after a deadline during which writes are still accepted (D8, P3-14)
    ATTEMPT_GRACE_S: int = 45
    # Opportunistic sweep of expired attempts (P3-26); token empty = internal sweep route returns 404
    ATTEMPT_SWEEP_INTERVAL_S: int = 60
    ATTEMPT_SWEEP_BATCH: int = 100
    ATTEMPT_SWEEP_TOKEN: str = ""
    # anyio worker-thread limit per process (L5). 0 = leave anyio's default (40). Matching it to
    # DB_POOL_SIZE + DB_MAX_OVERFLOW does not prevent the overload deadlock (B1); the admission gate below does.
    LMS_THREADPOOL_TOKENS: int = 20
    # Admission gate (B1, app/lms/core/admission.py): at most N requests per process inside the app. 0 = auto:
    # min(thread tokens, DB_POOL_SIZE + DB_MAX_OVERFLOW) minus the sweep's app-pool reserve (0 on Postgres).
    LMS_ADMISSION_LIMIT: int = 0
    # Longest wait for a slot before 503 server_busy (Retry-After: 2). <= 0 waits without a limit.
    LMS_ADMISSION_WAIT_SECONDS: float = 20.0
    # Rate limits (P3-28): DB-backed start/manual scoring; in-process autosave token bucket per (worker, user)
    ATTEMPT_START_RATE_PER_10M: int = 20
    # CP-1 (docs/designs/content-protection.md H1, M2): a day's new student attempts across assessments (staff previews
    # are not counted), item checks (each reveals a key) per minute and per day, and an in-process per-user limit on
    # content reads (attempt content/review/feedback, pages, modules, file downloads, video play) a minute
    ATTEMPT_START_RATE_PER_DAY: int = 150
    PRACTICE_CHECK_RATE_PER_MIN: int = 30
    PRACTICE_CHECK_RATE_PER_DAY: int = 600
    CONTENT_READ_RATE_PER_MIN: int = 300
    CONTENT_READ_BUCKET_MAX_USERS: int = 50_000
    # CP-1 (H2): live verified accounts one mailbox (canonical address: case, `+tag`, Gmail dots) may hold; the next
    # registration / verification / social sign-up / email change into it is refused (`email_mailbox_limit`)
    MAX_ACCOUNTS_PER_MAILBOX: int = 3
    # STUDENT_STEP1 S2 (inline lesson checks): new inline attempts per user and quiz a day; answers per user a minute
    INLINE_START_RATE_PER_DAY: int = 5
    INLINE_ANSWER_RATE_PER_MIN: int = 30
    GRADE_ITEM_RATE_PER_HOUR: int = 600
    AUTOSAVE_BUCKET_REQUESTS: int = 30
    AUTOSAVE_BUCKET_WINDOW_S: int = 30
    AUTOSAVE_BUCKET_MAX_USERS: int = 20000
    # Caps (P3-29)
    ASSESSMENT_MAX_ITEMS: int = 500
    ASSESSMENT_MAX_SECTIONS: int = 20
    ASSESSMENT_PICK_POOL_MAX: int = 1000
    ASSESSMENT_PICK_COUNT_MAX: int = 200
    ASSESSMENT_ITEM_POINTS_MAX: int = 1000
    AUTOSAVE_MAX_ENTRIES: int = 20
    AUTOSAVE_MAX_BODY_BYTES: int = 256 * 1024
    API_MAX_BODY_BYTES: int = 1024 * 1024
    PAYLOAD_CACHE_BYTES: int = 48 * 1024 * 1024
    PLAN_CACHE_BYTES: int = 16 * 1024 * 1024

    # --- Phase 4: grading (docs/archive/2026-10-23_PHASE_4_DESIGN.md) ---
    # Caps (P4-22)
    GRADING_BANDS_MAX: int = 50
    GRADING_CURVE_SEGMENTS_MAX: int = 20
    GRADING_TABLE_ROWS_MAX: int = 1000
    GRADING_THRESHOLDS_MAX: int = 10
    GRADING_LABEL_MAX_CHARS: int = 60
    GRADING_PREVIEW_MAX_POINTS: int = 1001
    GRADE_CATEGORIES_MAX: int = 30
    GRADES_REGRADE_MAX: int = 2000
    GRADES_REGRADE_CHUNK: int = 200
    # R6a rescore after a key / points fix (docs/designs/test-rescore.md): attempts per call / per transaction
    ATTEMPT_RESCORE_MAX: int = 500
    ATTEMPT_RESCORE_CHUNK: int = 25
    GRADES_RELEASE_MAX_IDS: int = 5000
    GRADING_MAX_BODY_BYTES: int = 64 * 1024
    GRADING_VERSION_CACHE_SIZE: int = 256
    # Rate limits (P4-21); override/excuse reuse GRADE_ITEM_RATE_PER_HOUR
    GRADES_RELEASE_RATE_PER_HOUR: int = 60
    GRADES_REGRADE_RATE_PER_HOUR: int = 30
    SCHEME_WRITE_RATE_PER_HOUR: int = 100
    SCHEME_PREVIEW_RATE_PER_MIN: int = 60

    # --- Phase 5 S3 ---
    # --- Phase 5 S4 settings (storage guard) --- (R2 free-tier guard, docs/archive/2026-10-23_PHASE_5_DESIGN.md section 6;
    # ASSET_MAX_UPLOAD_BYTES = 2 MiB is set above by S2)
    STORAGE_WARN_BYTES: int = 8_000_000_000  # 8 GB (decimal, like Cloudflare's 10 GB free tier): admin warning
    STORAGE_HARD_BYTES: int = 9_500_000_000  # 9.5 GB (decimal): new blobs refused (storage_full, HTTP 507)
    FILE_MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # PDF files
    FILE_ALLOWED_MIMES: list[str] = ["application/pdf"]
    STORAGE_SMOKE_RATE_PER_HOUR: int = 5
    # --- Phase 5 S4 end ---

    # Password hashing cost (bcrypt). 10 is OWASP's minimum and ~4x faster than 12 on small servers.
    BCRYPT_ROUNDS: int = 10

    # Email delivery: "resend", "brevo", "smtp" or "console" (prints to the server log).
    # Empty = pick automatically from whichever credentials are set.
    # Note: Render free instances block outbound SMTP ports, so use an HTTP API (Resend/Brevo) there.
    EMAIL_PROVIDER: str = ""
    # Sender (docs/runbooks/EMAIL_DOMAIN.md). Address from env only: EMAIL_FROM, else the legacy SMTP_FROM_EMAIL, else
    # SMTP_USER; no built-in domain default, so an unconfigured server refuses to send instead of using a domain nobody
    # verified. Read through email_service.sender_address().
    EMAIL_FROM: str = ""             # e.g. "noreply@<domain>" (must be verified with the provider)
    EMAIL_FROM_NAME: str = "Platform"  # default = per-language platform name in auth emails; any other value overrides
    RESEND_API_KEY: str = ""
    BREVO_API_KEY: str = ""
    # S4: the browser e2e backend only (scripts/e2e_backend.sh) reads private emails (the email-change link) from the
    # console log. Honoured only by the console provider outside production; never set it anywhere else.
    EMAIL_CONSOLE_SHOW_PRIVATE: bool = False

    # Email one-time codes (registration) and password reset
    EMAIL_CODE_TTL_MINUTES: int = 10
    EMAIL_CODE_MAX_ATTEMPTS: int = 5
    EMAIL_RESEND_COOLDOWN_SECONDS: int = 60
    PASSWORD_RESET_TTL_MINUTES: int = 60
    # Platform announcements (admin review 2026-12 #14): emails to every student go out in batches from the scheduled
    # internal route, at most this many per UTC day (Brevo free = 300 a day for ALL mail: codes and resets keep the rest)
    ANNOUNCEMENT_EMAIL_DAILY_LIMIT: int = 200
    ANNOUNCEMENT_EMAIL_BATCH: int = 50  # per run of the 2-hourly job (one request stays well under its 120 s timeout)

    # SMTP Email Configuration & Reset Flow
    SMTP_SERVER: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""  # legacy alias of EMAIL_FROM (used only when EMAIL_FROM is empty); prefer EMAIL_FROM
    FRONTEND_URL: str = "http://localhost:3000"

    # --- Phase 5 S1 begin ---
    # Seed the ORT courses from sample_ort_questions{,_ru}.csv when they have no bank (P5-4).
    # None: follows the environment (on unless ENVIRONMENT=production). Never seeds in production.
    ORT_SEED_SAMPLES: bool | None = None
    # --- Phase 5 S1 end ---

    # --- Phase 6 S1 begin --- (organizations, docs/archive/2026-10-25_PHASE_6_DESIGN.md section 4 step 1)
    # Placeholders for the platform organization; the owner renames it with PATCH /platform/organizations/{id}.
    PLATFORM_ORG_NAME: str = "BilimSpace"
    PLATFORM_ORG_SLUG: str = "platform"
    # --- Phase 6 S1 end ---
    # --- Phase 7a S2 begin --- (assignments and hand-ins, docs/archive/2026-10-26_PHASE_7A_DESIGN.md 3.5, owner question Q2 b)
    SUBMISSION_FILE_MAX_BYTES: int = 5 * 1024 * 1024        # student PDF hand-ins (images: ASSET_MAX_UPLOAD_BYTES)
    SUBMISSION_COURSE_MAX_BYTES: int = 500 * 1024 * 1024    # all student hand-in files of one course
    SUBMISSION_FILES_PER_ASSIGNMENT_MAX: int = 10           # file hand-ins per student per assignment
    SUBMISSION_TEXT_MAX_CHARS: int = 20_000
    SUBMISSION_SUBMIT_RATE_PER_HOUR: int = 60               # hand-ins per user (submission_submit_1h)
    SUBMISSION_UPLOAD_RATE_PER_HOUR: int = 30               # hand-in and feedback file uploads per user
    ASSIGNMENT_RUBRIC_MAX_CRITERIA: int = 30
    # --- Phase 7a S2 end ---
    # --- Phase 8a S1 begin --- (course structure, docs/archive/2026-10-28_PHASE_8A_DESIGN.md 5.1, 5.3, owner question Q4 a)
    COURSE_FILES_MAX_BYTES: int = 500 * 1024 * 1024  # live course files of one course (413 course_files_quota)
    PAGE_PREVIEW_RATE_PER_HOUR: int = 600            # POST /pages/preview per user
    # --- Phase 8a S1 end ---
    # --- Lesson videos begin --- (docs/designs/lesson-videos.md V2, V3)
    LMS_VIDEO_MAX_BYTES: int = 52_428_800  # one MP4 upload (50 MiB; 413 payload_too_large)
    LMS_VIDEO_COURSE_MAX_BYTES: int = 3_000_000_000  # live videos of one course (413 course_videos_quota; security review)
    LMS_VIDEO_URL_TTL_S: int = 300         # playback URL lifetime: R2 presign / dev stream token `exp` (CP-1 M3; the
    # player refreshes the URL 60 s before `expires_at` and on a playback error)
    # --- Lesson videos end ---
    # DIAGNOSTIC_ONBOARDING_DESIGN C.11: the diagnostic rollout flag, `off` | `allowlist` (default; the user ids of the
    # `platform_settings` row `features.diagnostic.allowlist`, empty = off) | `on`. D1 only reports it (Admin ->
    # Services, the gate card); the diagnostic itself arrives with D2-D5. E5 (docs/designs/e5-rollout.md): `off` is the
    # hard kill switch; otherwise the admin's stored mode (Admin -> Services, `features.diagnostic.mode`) wins when set.
    LMS_DIAGNOSTIC: str = "allowlist"
    # --- Phase 8b S1 begin --- (exam template preview, docs/archive/2026-10-28_PHASE_8B_DESIGN.md 5.1, P8B-2)
    SANDBOX_PREVIEW_KEEP: int = 20  # finished preview attempts kept per author on a template's sample quiz
    # --- Phase 8b S1 end ---
    # --- Phase 11 S1 begin --- (docs/archive/2026-11-02_PHASE_11_DESIGN.md 2; defaults of the owner questions in 9)
    PRIVACY_UNDER14_GATE: bool = True  # restrict an under-14 account until a parent consents
    PRIVACY_LEGACY_DEADLINE: Optional[datetime] = None  # legacy accounts past this are gated; None: never
    PRIVACY_LEGACY_GRACE_DAYS: int = 30  # days before the gate closes on an existing account that turns out under 14
    DATA_REQUEST_DUE_DAYS: int = 7  # Digital Code Art. 73: 7 working days; deletion «немедленно» (Art. 83)
    GUARDIAN_PAIRING_TTL_HOURS: int = 24
    PRACTICE_RETENTION_DAYS: int = 0  # 0 = off
    SECRET_KEY_PREVIOUS: str = ""
    SENTRY_DSN: str = ""
    # Any non-empty value: each process sends one test error to Sentry at start (docs/runbooks/SENTRY.md). Remove after.
    SENTRY_SELF_TEST: str = ""
    LOG_SAMPLE_2XX: float = 0.1
    # glibc malloc_trim(0) after a request that grew the process RSS by at least this many MB (0: off; no-op off Linux)
    LMS_MALLOC_TRIM_MB: int = 20
    # --- Phase 11 S1 end ---
    # --- S1 admin security begin --- (docs/state/ROADMAP.md S1, docs/archive/2026-11-06_DISCUSSION_ADMIN_CENTER.md A2/A3)
    # A platform admin without two-step login gets 403 `mfa_enrollment_required` on every platform-admin route except
    # the enrollment ones. The test suite turns it off (tests/conftest.py); the MFA tests turn it back on.
    ADMIN_MFA_REQUIRED: bool = True
    MFA_CHALLENGE_TTL_SECONDS: int = 300  # the step between the password and the code
    MFA_ISSUER: str = "BilimSpace"  # the name the authenticator app shows next to the account
    # --- S1 admin security end ---
    # --- Social sign-in begin --- (docs/archive/2026-12-04_AUTH_SOCIAL_DESIGN.md 7.1; app/lms/oauth). Secrets only in the host's env.
    # The backend's own public origin; redirect_uri = this + /api/v1/auth/<provider>/callback. Never derived from headers.
    OAUTH_PUBLIC_BASE_URL: str = ""
    GOOGLE_SIGN_IN_ENABLED: bool = True  # effective only with the client id, the secret and OAUTH_PUBLIC_BASE_URL
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    APPLE_SIGN_IN_ENABLED: bool = False  # built, switched off (design 6)
    APPLE_CLIENT_ID: str = ""  # the Services ID
    APPLE_TEAM_ID: str = ""
    APPLE_KEY_ID: str = ""
    APPLE_PRIVATE_KEY: str = ""  # .p8 PEM; "\n" escapes accepted
    OAUTH_FLOW_TTL_SECONDS: int = 600  # the flow cookie and the login ticket
    # Test and e2e hooks: production refuses to start unless they are the defaults (refuse_unsafe_oauth_urls)
    GOOGLE_OAUTH_AUTHORIZE_URL: str = "https://accounts.google.com/o/oauth2/v2/auth"
    GOOGLE_OAUTH_TOKEN_URL: str = "https://oauth2.googleapis.com/token"
    GOOGLE_OAUTH_JWKS_URL: str = "https://www.googleapis.com/oauth2/v3/certs"
    GOOGLE_OAUTH_ISSUERS: str = "https://accounts.google.com,accounts.google.com"
    # --- Social sign-in end ---

    # --- I5a infrastructure panel begin --- (docs/archive/2026-11-09_INFRA_PANEL_DESIGN.md 2, 5). Backend only; empty = the card
    # says "not connected" and no call is made. Email reuses RESEND_API_KEY / BREVO_API_KEY and EMAIL_PROVIDER.
    NEON_API_KEY: str = ""
    NEON_PROJECT_ID: str = "noisy-sound-20763725"
    RENDER_API_KEY: str = ""
    RENDER_SERVICE_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""  # Account Analytics Read only
    CLOUDFLARE_ACCOUNT_ID: str = ""  # empty: R2_ACCOUNT_ID
    INFRA_TTL_SECONDS: int = 1200  # snapshots older than this are refreshed on GET /platform/infra
    INFRA_REFRESH_RATE_PER_HOUR: int = 6  # manual refreshes per admin (infra_refresh_1h)
    # Usage monitoring (docs/archive/2026-12-05_USAGE_MONITORING_DESIGN.md 3, 9): read-only tokens; empty = "not connected".
    CLOUDFLARE_WORKER_NAME: str = "ort-web"  # the Workers card reuses CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID
    WORKERS_BILLING_DAY: int = 1  # day of month the Workers Paid included usage resets (the subscription day)
    BACKUP_B2_KEY_ID: str = ""  # Backblaze B2 application key: the backup bucket, Read Only, prefix db/
    BACKUP_B2_APPLICATION_KEY: str = ""
    BACKUP_B2_BUCKET: str = ""  # bucket name, for picking the bucket when the key allows several
    GITHUB_REPO: str = "azhybaevbaktynur-source/ort-platform"
    GITHUB_API_TOKEN: str = ""  # optional fine-grained PAT, Actions: Read-only (60 -> 5,000 requests/hour)
    SENTRY_API_TOKEN: str = ""  # internal integration token, org:read
    SENTRY_ORG_SLUG: str = ""
    SENTRY_API_BASE: str = "https://de.sentry.io"  # EU region organization
    SENTRY_BILLING_DAY: int = 1
    BACKUP_STALE_DAYS: int = 8  # no B2 object newer than this: `backup_stale` (critical)
    BREVO_PANEL_API_KEY: str = ""  # restricted read-only Brevo key for the panel; empty: BREVO_API_KEY
    # --- I5a infrastructure panel end ---

    # --- Finik QR payments begin --- (docs/designs/finik-payments.md; secrets only as Render env vars, never in the repo)
    # Off unless all of BASE_URL, API_KEY, ACCOUNT_ID, PRIVATE_KEY, WEBHOOK_PUBLIC_KEY and WEBHOOK_URL are set. The
    # base URL must be one of Finik's two hosts (`payments/finik.py` BASE_URLS); PEM values may use literal "\n".
    FINIK_BASE_URL: str = ""
    FINIK_API_KEY: str = ""
    FINIK_ACCOUNT_ID: str = ""
    FINIK_PRIVATE_KEY: str = ""         # our RSA private key (PEM): signs the create-payment request
    FINIK_WEBHOOK_PUBLIC_KEY: str = ""  # Finik's RSA public key (PEM): verifies the webhook
    FINIK_WEBHOOK_URL: str = ""         # the public webhook address Finik calls (its host and path are signed)
    # E5-style rollout of online payment: `off` (kill switch) | `allowlist` (Admin -> Services list) | `on`
    LMS_PAYMENTS: str = "allowlist"
    # --- Finik QR payments end ---

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()

DEFAULT_SECRET_KEY = "ort_secret_jwt_key_2026_super_secure_academic_prep"


def is_production() -> bool:
    return settings.ENVIRONMENT.strip().lower() == "production"


def refuse_unsafe_secret_keys() -> None:
    """Phase 11 S4 (PHASE_11_DESIGN 5.2): production never starts on the public default key, as the current key or as
    the previous one: anyone could forge login tokens with it."""
    if is_production() and DEFAULT_SECRET_KEY in (settings.SECRET_KEY, settings.SECRET_KEY_PREVIOUS):
        raise RuntimeError("SECRET_KEY or SECRET_KEY_PREVIOUS is the public default from the repository. Set SECRET_KEY.")
    refuse_unsafe_oauth_urls()


# Social sign-in (AUTH_SOCIAL_DESIGN 7.1): the Google endpoints may point at a stub only outside production
GOOGLE_OAUTH_URL_DEFAULTS = {
    name: Settings.model_fields[name].default
    for name in ("GOOGLE_OAUTH_AUTHORIZE_URL", "GOOGLE_OAUTH_TOKEN_URL", "GOOGLE_OAUTH_JWKS_URL", "GOOGLE_OAUTH_ISSUERS")
}


def refuse_unsafe_oauth_urls() -> None:
    """Production never starts with a Google endpoint other than Google's own: a stub there would accept any identity."""
    if not is_production():
        return
    changed = sorted(name for name, default in GOOGLE_OAUTH_URL_DEFAULTS.items() if getattr(settings, name) != default)
    if changed:
        raise RuntimeError(f"{', '.join(changed)} must keep the default value on production.")
