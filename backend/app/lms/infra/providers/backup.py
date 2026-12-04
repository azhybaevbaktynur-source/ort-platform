"""Backups: the Backblaze B2 listing of `db/` (the truth: size, date, count) plus the last runs of the GitHub workflow
`backup.yml` (OK / failed and the run link) (USAGE_MONITORING_DESIGN 2, 6).

B2: `b2_authorize_account` with a read-only, bucket-restricted key, then one `b2_list_file_names` (both Class C, free);
above 1,000 files the rest (`nextFileName`) is ignored and `truncated` is set. GitHub: one GET, unauthenticated unless
`GITHUB_API_TOKEN` is set; any failure there keeps the B2 figures and sets `runs_unavailable` (and `partial`).

The B2 authorization token returned by the first call is used in one request header and dropped; it is never stored.
The listing's `apiUrl` must be a `https://*.backblazeb2.com` URL, so the token never goes anywhere else."""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlsplit

import httpx

from app.core.config import settings
from app.lms.infra.providers import ProviderError, obj, opt_int, opt_str, request_json

NAME = "backup"
B2_AUTHORIZE = "https://api.backblazeb2.com/b2api/v3/b2_authorize_account"
GITHUB_API = "https://api.github.com"
WORKFLOW = "backup.yml"
PREFIX = "db/"
MAX_FILES = 1000
FREE_STORAGE_BYTES = 10_000_000_000  # B2: "first 10 GB always free" (https://www.backblaze.com/cloud-storage/pricing)
KEY_PATTERN = re.compile(r"^db/ort-\d{4}-\d{2}-\d{2}-[0-9a-f]{12}\.dump\.age$")  # scripts/backup naming

# GitHub's documented values; anything else is stored as "other" (no provider text reaches the payload)
RUN_CONCLUSIONS = frozenset({"success", "failure", "cancelled", "skipped", "timed_out", "action_required", "neutral",
                             "stale", "startup_failure"})
RUN_EVENTS = frozenset({"schedule", "workflow_dispatch", "push"})

@dataclass(frozen=True)
class BackupStatus:
    storage_bytes: int
    copies: int
    truncated: bool  # more than 1,000 files: the figures cover the first 1,000
    last_backup_at: Optional[str]  # ISO, the newest upload
    last_backup_bytes: Optional[int]
    last_backup_key: Optional[str]  # only when it matches our own naming pattern
    last_run_conclusion: Optional[str]
    last_run_at: Optional[str]
    last_run_url: Optional[str]
    last_run_event: Optional[str]
    runs_unavailable: bool
    partial: bool


def connection() -> str:
    return "connected" if settings.BACKUP_B2_KEY_ID and settings.BACKUP_B2_APPLICATION_KEY else "not_connected"


def dashboard_url() -> str:
    return "https://secure.backblaze.com/b2_buckets.htm"


def _b2_api_url(value) -> str:
    url = opt_str(value, 200)
    parts = urlsplit(url or "")
    host = parts.hostname or ""
    if parts.scheme != "https" or not (host == "backblazeb2.com" or host.endswith(".backblazeb2.com")):
        raise ProviderError("bad_response")
    return f"https://{host}"


def _bucket_id(allowed: dict) -> str:
    buckets = allowed.get("buckets")
    if not isinstance(buckets, list) or not buckets:
        raise ProviderError("bad_response")  # the key must be restricted to the backup bucket (design 9)
    chosen = None
    for b in buckets:
        b = obj(b)
        if settings.BACKUP_B2_BUCKET and b.get("name") == settings.BACKUP_B2_BUCKET:
            chosen = b
            break
    chosen = chosen or obj(buckets[0])
    bucket = opt_str(chosen.get("id"), 100)
    if not bucket:
        raise ProviderError("bad_response")
    return bucket


def _iso_ms(ms: Optional[int]) -> Optional[str]:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _b2(client: httpx.Client) -> dict:
    basic = base64.b64encode(
        f"{settings.BACKUP_B2_KEY_ID}:{settings.BACKUP_B2_APPLICATION_KEY}".encode()).decode()
    auth = obj(request_json(client, "GET", B2_AUTHORIZE, headers={"Authorization": f"Basic {basic}"}))
    storage = obj(obj(auth.get("apiInfo")).get("storageApi"))
    allowed = storage.get("allowed") if isinstance(storage.get("allowed"), dict) else obj(auth.get("allowed", {}))
    api_url = _b2_api_url(storage.get("apiUrl"))
    bucket = _bucket_id(allowed)
    token = auth.get("authorizationToken")
    if not isinstance(token, str) or not token:
        raise ProviderError("bad_response")
    listing = obj(request_json(client, "POST", f"{api_url}/b2api/v3/b2_list_file_names",
                               headers={"Authorization": token},
                               json={"bucketId": bucket, "prefix": PREFIX, "maxFileCount": MAX_FILES}))
    files = listing.get("files")
    if not isinstance(files, list):
        raise ProviderError("bad_response")
    total, copies, newest = 0, 0, None
    for f in files[:MAX_FILES]:
        f = obj(f)
        if f.get("action", "upload") != "upload":
            continue  # hide markers and folders
        size = opt_int(f.get("contentLength")) or 0
        at = opt_int(f.get("uploadTimestamp"))
        total += size
        copies += 1
        if at is not None and (newest is None or at > newest[0]):
            newest = (at, size, f.get("fileName"))
    key = newest[2] if newest and isinstance(newest[2], str) and KEY_PATTERN.match(newest[2]) else None
    return {"storage_bytes": total, "copies": copies, "truncated": bool(listing.get("nextFileName")),
            "last_backup_at": _iso_ms(newest[0]) if newest else None,
            "last_backup_bytes": newest[1] if newest else None, "last_backup_key": key}


def _github(client: httpx.Client) -> dict:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.GITHUB_API_TOKEN:
        headers["Authorization"] = f"Bearer {settings.GITHUB_API_TOKEN}"
    body = obj(request_json(client, "GET", f"{GITHUB_API}/repos/{settings.GITHUB_REPO}/actions/workflows/{WORKFLOW}/runs",
                            headers=headers, params={"per_page": 5, "status": "completed"}))
    runs = body.get("workflow_runs")
    if not isinstance(runs, list):
        raise ProviderError("bad_response")
    if not runs:
        return {"last_run_conclusion": None, "last_run_at": None, "last_run_url": None, "last_run_event": None}
    run = obj(runs[0])  # newest first
    url = opt_str(run.get("html_url"), 200)
    conclusion = opt_str(run.get("conclusion"), 32)
    event = opt_str(run.get("event"), 32)
    return {"last_run_conclusion": conclusion if conclusion in RUN_CONCLUSIONS else ("other" if conclusion else None), "last_run_at": opt_str(run.get("run_started_at")),
            "last_run_url": url if url and url.startswith("https://github.com/") else None,
            "last_run_event": event if event in RUN_EVENTS else ("other" if event else None)}


def fetch(client: httpx.Client) -> BackupStatus:
    b2 = _b2(client)  # a B2 failure fails the card: it is the source of truth
    try:
        runs, unavailable = _github(client), False
    except ProviderError:  # rate limit (60/h unauthenticated, shared egress IP), outage: B2 figures stay
        runs = {"last_run_conclusion": None, "last_run_at": None, "last_run_url": None, "last_run_event": None}
        unavailable = True
    return BackupStatus(**b2, **runs, runs_unavailable=unavailable, partial=unavailable)
