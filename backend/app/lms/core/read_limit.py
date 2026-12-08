"""CP-1 (docs/designs/content-protection.md M2): a light per-user limit on content reads.

Attempt content / review / practice feedback, pages, the modules outline, course file downloads and video play call
`check(user_id)`. The limit (`CONTENT_READ_RATE_PER_MIN`, default 300 a minute) is far above real use (a student opens
a few pages or sections a minute) and only stops scripts. It is in-process on purpose: a content read must not cost a
database write on the rate-limit pool (2 + 3 connections), and production runs one worker (`render.yaml`), so the
window is effectively global. A fixed one-minute window per user, LRU-bounded like the autosave bucket."""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

from app.core.config import settings
from app.lms.core.errors import RateLimited

_WINDOW_S = 60
_counts: "OrderedDict[str, tuple[int, int]]" = OrderedDict()  # user -> (window start, count)
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _counts.clear()


def check(user_id) -> None:
    """Count one content read; 429 `rate_limited` with `retry_after_seconds` past the limit."""
    limit = int(settings.CONTENT_READ_RATE_PER_MIN)
    if limit <= 0:
        return
    key = str(user_id)
    now = int(time.time())
    window = now - now % _WINDOW_S
    with _lock:
        start, count = _counts.pop(key, (window, 0))
        if start != window:
            start, count = window, 0
        count += 1
        _counts[key] = (start, count)
        while len(_counts) > settings.CONTENT_READ_BUCKET_MAX_USERS:
            _counts.popitem(last=False)
    if count > limit:
        raise RateLimited("Too many requests", details={"retry_after_seconds": max(1, start + _WINDOW_S - now)})
