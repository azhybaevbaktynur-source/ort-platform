"""Request log (PHASE_11_DESIGN 7). Pure ASGI, no body read. Logs request_id, method, route template, status, ms and
user_id only: never the email, IP, query string, raw path (it can hold tokens or codes) or body. 5xx and slow (> 1 s)
requests are always logged, other answers by LOG_SAMPLE_2XX.

Memory (Render free, 512 MB): each line also carries `rss_mb` (process RSS after the request) and `rss_delta_mb` (after
minus before; process-wide, so concurrent requests share it: a hint, not an exact cost). RSS comes from
/proc/self/statm on Linux, elsewhere from getrusage's peak RSS. A request that grew RSS by >= LMS_MALLOC_TRIM_MB
calls glibc `malloc_trim(0)` to hand freed heap pages back to the OS (no-op where glibc is unavailable; 0 turns it
off)."""
from __future__ import annotations

import ctypes
import logging
import os
import random
import sys
import time
import uuid
from typing import Callable, Optional, Union

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings

logger = logging.getLogger("app.request")
SLOW_MS = 1000.0
_MB = 1024 * 1024
try:
    _PAGE = os.sysconf("SC_PAGE_SIZE")
except (AttributeError, ValueError, OSError):
    _PAGE = 4096


def rss_bytes() -> Optional[int]:
    """Current RSS (Linux: /proc/self/statm, one small read), else the peak RSS from getrusage; None if neither."""
    try:
        with open("/proc/self/statm", "rb") as fh:
            return int(fh.read().split()[1]) * _PAGE
    except (OSError, ValueError, IndexError):
        pass
    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(peak) if sys.platform == "darwin" else int(peak) * 1024  # macOS: bytes; Linux/BSD: KiB
    except Exception:  # noqa: BLE001  (no resource module, e.g. Windows)
        return None


_trim_fn: Union[None, bool, Callable[[int], int]] = None  # None: not resolved yet; False: unavailable


def _resolve_malloc_trim() -> Union[bool, Callable[[int], int]]:
    if not sys.platform.startswith("linux"):
        return False
    try:
        fn = ctypes.CDLL("libc.so.6").malloc_trim
    except (OSError, AttributeError):  # musl and other libcs have no malloc_trim
        return False
    fn.argtypes = [ctypes.c_size_t]
    fn.restype = ctypes.c_int
    return fn


def malloc_trim() -> bool:
    """glibc malloc_trim(0); False (and nothing done) where it is unavailable."""
    global _trim_fn
    if _trim_fn is None:
        _trim_fn = _resolve_malloc_trim()
    if not _trim_fn:
        return False
    try:
        _trim_fn(0)
    except Exception:  # noqa: BLE001  (never fail a request over housekeeping)
        return False
    return True


def maybe_trim(delta_bytes: Optional[int]) -> bool:
    """Trim after a request that grew RSS by >= LMS_MALLOC_TRIM_MB (0 or less: off)."""
    limit = settings.LMS_MALLOC_TRIM_MB
    if limit <= 0 or delta_bytes is None or delta_bytes < limit * _MB:
        return False
    return malloc_trim()


def _user_id(scope: Scope) -> Optional[str]:
    """`sub` of a validly signed bearer token, for the log only: a forged token must not write a user id into the log."""
    from app.lms.core.deps import _claims_from_authorization  # local: deps imports the app's settings and models

    for name, value in scope["headers"]:
        if name == b"authorization":
            try:
                sub = _claims_from_authorization(value.decode("latin-1")).get("sub")
            except Exception:
                return None
            return str(sub)[:64] if sub is not None else None
    return None


def _route(scope: Scope) -> str:
    effective = (scope.get("fastapi") or {}).get("effective_route_context")
    template = getattr(effective, "path_format", None) or getattr(scope.get("route"), "path_format", None)
    return template if isinstance(template, str) and template else "unmatched"


class RequestLogMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        rss_before = rss_bytes()
        status = {"code": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            ms = (time.perf_counter() - started) * 1000
            code = status["code"]
            rss_after = rss_bytes()
            delta = rss_after - rss_before if rss_after is not None and rss_before is not None else None
            if code >= 500 or ms > SLOW_MS or random.random() < settings.LOG_SAMPLE_2XX:
                logger.log(
                    logging.ERROR if code >= 500 else logging.INFO,
                    "request",
                    extra={
                        "request_id": request_id,
                        "method": scope["method"],
                        "route": _route(scope),
                        "status": code,
                        "ms": round(ms, 1),
                        "user_id": _user_id(scope),
                        "rss_mb": round(rss_after / _MB, 1) if rss_after is not None else None,
                        "rss_delta_mb": round(delta / _MB, 1) if delta is not None else None,
                    },
                )
            maybe_trim(delta)
