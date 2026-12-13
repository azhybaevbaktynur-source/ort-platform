"""Phase 7b S5: cross-origin downloads keep the server's file name (the frontend reads `Content-Disposition`)."""
from starlette.middleware.cors import CORSMiddleware


def test_main_app_exposes_content_disposition():
    from app.main import app

    cors = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    assert "Content-Disposition" in (cors.kwargs.get("expose_headers") or [])


def test_main_app_caches_preflights_for_two_hours():
    """perf 2026-12-13: a preflight answer is reused for Chrome's maximum (7200 s), not Starlette's 600 s."""
    from app.main import app

    cors = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    assert cors.kwargs.get("max_age") == 7200
