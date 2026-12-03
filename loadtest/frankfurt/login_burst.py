"""Frankfurt load test, scenario 1: a REAL sign-in burst (POST /auth/login, bcrypt on the server; no minted tokens).

  run_frankfurt.sh login <students> simultaneous|staggered [spread_s]

  simultaneous  every student fires at t0; LT_LOGIN_CONNS (default 1000) open connections cap the true concurrency
  staggered     students spread evenly over spread_s seconds (default LT_LOGIN_SPREAD_S or 600 s: a countdown page
                that opens 10 minutes before the exam)
A client retries like the app: on 429/503 after Retry-After (at most 3 tries), on a transport error after 2 s.
Tokens of successful sign-ins go to lt_tokens (the exam scenario reuses them: tokens live 3 days). A successful
sign-in never counts against the app's rate limits (only failures do, `auth.py` login), so the burst needs no bypass.
"""
import asyncio
import json
import os
import random
import sys
import time
from collections import Counter

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402

import lt_common as C  # noqa: E402
from exam_load import summarize  # noqa: E402


async def _burst(pairs, password, mode, spread_s, conns):
    """pairs: [(user_id, email)]. Returns (events, tokens, counters)."""
    ev, tokens, c = [], {}, Counter()
    limits = httpx.Limits(max_connections=conns, max_keepalive_connections=conns)
    t0 = time.time() + 3
    async with httpx.AsyncClient(base_url=C.api_origin(), limits=limits, timeout=httpx.Timeout(60.0)) as cl:
        async def one(i, uid, email):
            at = t0 if mode == "simultaneous" else t0 + spread_s * i / max(len(pairs), 1)
            d = at - time.time()
            if d > 0:
                await asyncio.sleep(d)
            for k in range(3):
                t, p = time.time(), time.perf_counter()
                try:
                    r = await cl.post("/api/v1/auth/login", json={"email": email, "password": password, "lang": "ru"})
                    code = r.status_code
                    c["bytes_down"] += r.num_bytes_downloaded + 200
                    c["bytes_up"] += len(r.request.content or b"") + 400
                except Exception as e:
                    r, code = None, type(e).__name__
                ev.append((round(t - t0, 3), round((time.perf_counter() - p) * 1000, 2), code))
                if code == 200:
                    tokens[uid] = r.json()["access_token"]
                    return
                c[f"try{k}_{code}"] += 1
                if r is not None and code in (429, 503):
                    await asyncio.sleep(float(r.headers.get("Retry-After", "2")) + random.random())
                elif r is not None:
                    return  # 401/403/422: a retry would not help
                else:
                    await asyncio.sleep(2)
            c["gave_up"] += 1

        await asyncio.gather(*(one(i, u, e) for i, (u, e) in enumerate(pairs)))
    return ev, tokens, c


def store_tokens(tokens: dict) -> None:
    from sqlalchemy import text
    rows = [{"u": u, "t": t} for u, t in tokens.items()]
    with C.engine().begin() as c:
        for k in range(0, len(rows), 1000):
            c.execute(text("INSERT INTO lt_tokens (user_id, token) VALUES (:u, :t) ON CONFLICT (user_id) DO UPDATE "
                           "SET token = EXCLUDED.token, issued_at = now()"), rows[k:k + 1000])


def fresh_tokens(uids: list, max_age_h: float = 48) -> dict:
    from sqlalchemy import text
    with C.engine().connect() as c:
        rows = c.execute(text("SELECT user_id, token FROM lt_tokens WHERE issued_at > now() - make_interval(hours => :h)"
                              " AND user_id = ANY(:u)"), {"h": max_age_h, "u": list(uids)}).all()
    return dict(rows)


def ensure_tokens(uids: list, rate_per_s: float) -> tuple[dict, dict]:
    """Tokens for every uid: reused from lt_tokens, the rest signed in at a steady rate before the run."""
    st = C.state()
    have = fresh_tokens(uids)
    missing = [u for u in uids if u not in have]
    info = {"reused": len(have), "signed_in": 0}
    if missing:
        email = dict(zip(st["students"], st["emails"]))
        ev, tok, c = asyncio.run(_burst([(u, email[u]) for u in missing], st["student_password"], "staggered",
                                        len(missing) / rate_per_s, 200))
        store_tokens(tok)
        have.update(tok)
        info.update(signed_in=len(tok), failed=len(missing) - len(tok), counters=dict(c),
                    login=summarize({"login": ev}).get("login"))
    return have, info


def run(n: int, mode: str, spread_s: float, label: str) -> dict:
    st = C.state()
    if n > len(st["students"]):
        sys.exit(f"the seed has {len(st['students'])} students")
    pairs = list(zip(st["students"][:n], st["emails"][:n]))
    conns = int(os.environ.get("LT_LOGIN_CONNS", "1000"))
    t = time.time()
    ev, tokens, c = asyncio.run(_burst(pairs, st["student_password"], mode, spread_s, conns))
    store_tokens(tokens)
    wall = time.time() - t
    s = summarize({"login": ev})["login"]
    codes = Counter(str(e[2]) for e in ev)
    out = {"label": label, "scenario": "login", "mode": mode, "students": n, "spread_s": spread_s if mode == "staggered"
           else 0, "conns": conns, "wall_s": round(wall, 1), "signed_in": len(tokens), "failed": n - len(tokens),
           "logins_per_s": round(len(tokens) / max(wall - 3, 1), 1), "login": s, "codes": dict(codes),
           "counters": dict(c), "bytes_down": c["bytes_down"], "bytes_up": c["bytes_up"],
           "rate_503_pct": round(100 * codes.get("503", 0) / max(len(ev), 1), 3)}
    print(json.dumps(out, indent=1))
    return out
