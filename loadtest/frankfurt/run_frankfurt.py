"""Frankfurt load test runner (docs/designs/frankfurt-loadtest-plan.md). Call it through run_frankfurt.sh.

  run_frankfurt.sh guard                                   # guards + handshake + /health of API_ORIGIN, nothing else
  run_frankfurt.sh seed <students>                         # synthetic seed (lt_seed.py)
  run_frankfurt.sh login <students> simultaneous|staggered [spread_s]
  run_frankfurt.sh exam <students>                         # reset, tokens, full ORT sitting, finalize, verify, verdict
  run_frankfurt.sh cron                                    # on the Render cron job: runs the step in LT_STEP once
  run_frankfurt.sh fetch                                   # copy lt_results rows into loadtest/results/ (laptop)
  run_frankfurt.sh summary                                 # one line per stored result (the ladder table)

Env (required): API_ORIGIN (temporary load-test API, never production), LT_DATABASE_URL (the load-test database,
direct host; used for seed, tokens, finalize polling, verify and results).
Env (optional): LT_PLAN_NAME (Render instance of the API under test, e.g. pro_plus; goes into the label),
LT_LABEL, LT_RAMP_S 300, LT_SECTION_S 180, LT_LAST_S 120, LT_PROCS 6, LT_CONNS 48, LT_READERS (default 2 % of the
students), LT_RESULT_P 0.5, LT_LOGIN_RATE 20 (sign-ins per second before an exam for students without a fresh token),
LT_RESET 1 (empty the attempts of earlier runs first: keeps the database under the Neon Free 1 GB),
LT_VERIFY_WAIT_S 300, LT_OUT (scratch dir, default /tmp/lt_frankfurt), LT_PG_PROXY_STATS (local dry run only).
Pass criteria (owner, 2026-12-03): 0 lost answers; p95 autosave < 500 ms; p95 start < 2 s; every attempt finalized;
503 rate < 0.5 %. A run whose generator lagged (event loop p99 > 250 ms) is marked invalid, not failed.
"""
import json
import os
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.getcwd())
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import lt_common as C  # noqa: E402

OUT = os.environ.get("LT_OUT", "/tmp/lt_frankfurt")
CRITERIA = {"lost_answers": 0, "autosave_p95_ms": 500, "start_p95_ms": 2000, "rate_503_pct": 0.5,
            "generator_loop_lag_p99_ms": 250}
EGRESS_KB_PER_STUDENT = 400  # database -> API bytes per student and full run, measured locally (plan §6), rounded up


def _label(kind: str, n: int, extra: str = "") -> str:
    if os.environ.get("LT_LABEL"):
        return os.environ["LT_LABEL"]
    plan = os.environ.get("LT_PLAN_NAME", "unknown")
    return f"{plan}_{kind}_{n}{('_' + extra) if extra else ''}_{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}"


def _env(**kw) -> dict:
    e = dict(os.environ)
    e["DATABASE_URL"] = C.db_url()
    e.setdefault("LMS_STORAGE_DRIVER", "db")
    e.update({k: str(v) for k, v in kw.items()})
    return e


def cmd_guard() -> dict:
    g = C.guard(need_api=True)
    hs = C.handshake()
    out = {"guard": g, "health": hs["health"], "teacher_login_ms": hs["login_ms"]}
    print(json.dumps(out, indent=1))
    return out


def cmd_seed(n: int) -> dict:
    import lt_seed
    return lt_seed.seed(n)


def cmd_login(n: int, mode: str, spread: float) -> dict:
    import login_burst
    C.guard(need_api=True)
    C.ensure_tables()
    C.handshake()
    label = _label("login", n, mode)
    out = login_burst.run(n, mode, spread, label)
    out["health"] = C.handshake()["health"]
    out["plan"] = os.environ.get("LT_PLAN_NAME")
    C.save_result(label, "login", out)
    return out


def reset_attempts() -> None:
    """Synthetic database only (guard ran): drop the attempts of earlier runs and the rate-limit counters."""
    from sqlalchemy import text
    with C.engine().begin() as c:
        c.execute(text("TRUNCATE attempts CASCADE"))
        c.execute(text("DELETE FROM rate_limit_buckets"))


def wait_finalized(aid: str, tokens: dict, wait_s: float) -> dict:
    """Poll until no attempt of the run is in progress. Every 20 s one student opens their attempt, as students do
    after an exam: that request also lets the app's opportunistic sweep run (sweep.maybe_schedule_sweep)."""
    import httpx
    from sqlalchemy import text
    t = time.time()
    eng = C.engine()
    with httpx.Client(base_url=C.api_origin() + "/api/v1", timeout=60) as cl:
        while True:
            with eng.connect() as c:
                rows = c.execute(text("SELECT id::text, user_id FROM attempts WHERE assessment_id = :a "
                                      "AND status = 'in_progress' LIMIT 5"), {"a": aid}).all()
                left = c.execute(text("SELECT count(*) FROM attempts WHERE assessment_id = :a "
                                      "AND status = 'in_progress'"), {"a": aid}).scalar()
            if not left or time.time() - t > wait_s:
                return {"in_progress_after_wait": left, "finalize_wait_s": round(time.time() - t, 1)}
            for att, uid in rows[:2]:
                if uid in tokens:
                    try:
                        cl.get(f"/attempts/{att}", headers={"Authorization": f"Bearer {tokens[uid]}"})
                    except Exception:
                        pass
            time.sleep(20)


def evaluate(label: str, n: int, fin: dict, pg_bytes: dict | None) -> dict:
    res = json.load(open(os.path.join(C.RESULTS, f"exam_{label}.json")))
    ver = json.load(open(os.path.join(C.RESULTS, f"exam_{label}_verify.json")))
    ep = res["endpoints"]
    total = sum(e["n"] for e in ep.values())
    n503 = sum(e["codes"].get("503", 0) for e in ep.values())
    nerr = sum(sum(v for k, v in e["codes"].items() if not k.isdigit() or int(k) >= 500) for e in ep.values())
    lag = max([v for k, v in res["counters"].items() if k.startswith("loop_lag_p99_ms")] or [0])
    m = {"lost_answers": ver["lost_answers"],
         "autosave_p95_ms": (ep.get("autosave") or {}).get("p95_ms"),
         "start_p95_ms": (ep.get("start") or {}).get("p95_ms"),
         "submit_p95_ms": (ep.get("submit") or {}).get("p95_ms"),
         "rate_503_pct": round(100 * n503 / max(total, 1), 3),
         "rate_5xx_or_transport_pct": round(100 * nerr / max(total, 1), 3),
         "started_ok": res["started_ok"], "attempts": ver["attempts"], "in_progress_left": ver["in_progress_left"],
         "generator_loop_lag_p99_ms": lag, "requests": total}
    checks = {"lost_answers": m["lost_answers"] == 0,
              "autosave_p95": m["autosave_p95_ms"] is not None and m["autosave_p95_ms"] < CRITERIA["autosave_p95_ms"],
              "start_p95": m["start_p95_ms"] is not None and m["start_p95_ms"] < CRITERIA["start_p95_ms"],
              "all_finalized": m["started_ok"] == n and m["attempts"] == n and m["in_progress_left"] == 0,
              "rate_503": m["rate_503_pct"] < CRITERIA["rate_503_pct"],
              "integrity_other": all(ver[k] == 0 for k in ("graded_at_missing", "attempts_with_ungraded_items",
                                                           "raw_score_mismatch", "open_sections_on_finalized",
                                                           "key_mismatch", "answers_after_grading"))
              and ver["attempts_per_user_max"] <= 1}
    valid = lag <= CRITERIA["generator_loop_lag_p99_ms"]
    verdict = "invalid_generator" if not valid else ("pass" if all(checks.values()) else "fail")
    readers = {k: ep[k] for k in ("home", "catalog_exams", "catalog_courses", "result") if k in ep}
    per_student = {"bytes_down": round(res["bytes_down"] / max(n, 1)), "bytes_up": round(res["bytes_up"] / max(n, 1))}
    out = {"label": label, "scenario": "exam", "plan": os.environ.get("LT_PLAN_NAME"), "students": n,
           "readers": res.get("readers"), "verdict": verdict, "checks": checks, "metrics": m, "criteria": CRITERIA,
           "finalize": fin, "reader_endpoints": readers, "bytes_down": res["bytes_down"], "bytes_up": res["bytes_up"],
           "bytes_per_student": per_student, "wall_s": res["wall_s"], "exam": res["exam"],
           "phases": {w: {k: v for k, v in ph.items() if k != "endpoints"} | {
               "p95_ms": {name: e["p95_ms"] for name, e in ph["endpoints"].items()}} for w, ph in res["phases"].items()},
           "verify": {k: v for k, v in ver.items() if k != "lost_examples"}}
    if pg_bytes is not None:
        out["db_bytes"] = pg_bytes
        out["db_bytes_per_student"] = {k: round(v / max(n, 1)) for k, v in pg_bytes.items() if isinstance(v, (int, float))}
    return out


def _bytes_delta(a, b):
    if not a or not b:
        return None
    return {k: b[k] - a[k] for k in ("to_client", "to_server") if k in a and k in b}


def egress_budget(n: int) -> dict:
    """Neon Free suspends a project's compute for the rest of the month after 5 GB of egress, and the app's own traffic
    to the database counts. Estimate the egress of the runs stored so far plus this one and refuse a run that would
    cross LT_DB_EGRESS_BUDGET_GB (default 4.5). Per-student cost from the local dry run (FRANKFURT_LOADTEST_PLAN §6);
    LT_DB_EGRESS_BUDGET_GB=0 switches the check off (a paid Neon plan)."""
    from sqlalchemy import text
    budget = float(os.environ.get("LT_DB_EGRESS_BUDGET_GB", "4.5"))
    per = float(os.environ.get("LT_DB_EGRESS_KB_PER_STUDENT", str(EGRESS_KB_PER_STUDENT))) * 1000
    with C.engine().connect() as c:
        done = c.execute(text("SELECT coalesce(sum((body->>'students')::int), 0) FROM lt_results WHERE kind = 'exam'"
                              " AND body->>'plan' IS DISTINCT FROM 'dry_local'")).scalar()
    used, need = done * per / 1e9, n * per / 1e9
    out = {"budget_gb": budget, "estimated_used_gb": round(used, 2), "this_run_gb": round(need, 2)}
    if budget > 0 and used + need > budget:
        C.die(f"Neon egress budget: about {used:.2f} GB used, this run needs {need:.2f} GB, budget {budget} GB. "
              "Check the real figure (Neon console > project > Usage), then use a fresh load-test project or raise "
              "LT_DB_EGRESS_BUDGET_GB (FRANKFURT_LOADTEST_PLAN §6)")
    return out


def cmd_exam(n: int) -> dict:
    import login_burst
    C.guard(need_api=True)
    C.ensure_tables()
    st = C.state()
    hs = C.handshake()
    budget = egress_budget(n)
    readers = int(os.environ.get("LT_READERS", str(round(n * 0.02))))
    if n + readers > len(st["students"]):
        sys.exit(f"the seed has {len(st['students'])} students; this run needs {n} + {readers} readers")
    label = _label("exam", n)
    os.makedirs(OUT, exist_ok=True)
    if os.environ.get("LT_RESET", "1") == "1":
        reset_attempts()
    uids = st["students"][:n + readers]
    tokens, tok_info = login_burst.ensure_tokens(uids, float(os.environ.get("LT_LOGIN_RATE", "20")))
    if len(tokens) < len(uids):
        sys.exit(f"only {len(tokens)} of {len(uids)} students could sign in: {json.dumps(tok_info)[:500]}")
    tokens[st["teacher_id"]] = hs["teacher_token"]
    tok_path, state_path = os.path.join(OUT, "tokens.json"), os.path.join(OUT, "state.json")
    json.dump(tokens, open(tok_path, "w"))
    json.dump({k: st[k] for k in ("course_id", "teacher_id", "bank_id", "students")}, open(state_path, "w"))
    b0 = C.pg_proxy_bytes()
    ramp, sec, last = (os.environ.get(k, d) for k, d in (("LT_RAMP_S", "300"), ("LT_SECTION_S", "180"), ("LT_LAST_S", "120")))
    procs = os.environ.get("LT_PROCS", "6")
    env = _env(LT_BASE=C.api_origin(), LT_STATE=state_path, LT_TOKENS=tok_path, LT_OUT=OUT, LT_READERS=readers,
               LT_RESULT_P=os.environ.get("LT_RESULT_P", "0.5"))
    r = subprocess.run([sys.executable, os.path.join(C.LOADTEST, "exam_load.py"), label, str(n), ramp, sec, last, procs],
                       env=env)
    if r.returncode:
        sys.exit(f"exam_load failed ({r.returncode})")
    b1 = C.pg_proxy_bytes()
    res = json.load(open(os.path.join(C.RESULTS, f"exam_{label}.json")))
    fin = wait_finalized(res["exam"]["assessment_id"], tokens, float(os.environ.get("LT_VERIFY_WAIT_S", "300")))
    b2 = C.pg_proxy_bytes()
    r = subprocess.run([sys.executable, os.path.join(C.LOADTEST, "exam_verify.py"), label], env=_env(LT_HOOKS="0"),
                       stdout=subprocess.DEVNULL)
    if r.returncode:
        sys.exit(f"exam_verify failed ({r.returncode})")
    b3 = C.pg_proxy_bytes()
    pg = None
    if b0:
        pg = {"exam_to_client": _bytes_delta(b0, b1)["to_client"], "exam_to_server": _bytes_delta(b0, b1)["to_server"],
              "finalize_to_client": _bytes_delta(b1, b2)["to_client"], "verify_to_client": _bytes_delta(b2, b3)["to_client"]}
    out = evaluate(label, n, fin, pg)
    out["tokens"] = {k: v for k, v in tok_info.items() if k != "counters"}
    out["egress_budget"] = budget
    out["health"] = C.handshake()["health"]
    path = C.save_result(label, "exam", out)
    print(json.dumps({k: out[k] for k in ("label", "verdict", "checks", "metrics", "bytes_per_student")}, indent=1))
    print("saved", path)
    return out


def cmd_cron() -> None:
    """Render cron job entry: LT_STEP holds the step ("exam 3000", "login 6000 simultaneous"); LT_RUN_ID makes a manual
    trigger run it once (a second trigger with the same id only prints the stored result)."""
    from sqlalchemy import text
    step, run_id = os.environ.get("LT_STEP", ""), os.environ.get("LT_RUN_ID", "")
    if not step or not run_id:
        sys.exit("LT_STEP and LT_RUN_ID must be set")
    C.guard(need_api=True)
    C.ensure_tables()
    with C.engine().connect() as c:
        done = c.execute(text("SELECT body FROM lt_results WHERE kind = 'cron' AND label = :l"), {"l": run_id}).first()
    if done:
        print("already ran:", json.dumps(done[0]))
        return
    t = time.time()
    args = shlex.split(step)
    status = "ok"
    try:
        main(args)
    except SystemExit as e:
        status = f"exit {e.code}"
    C.save_result(run_id, "cron", {"step": step, "status": status, "seconds": round(time.time() - t, 1)})
    print("cron step", step, status)


def cmd_fetch() -> None:
    from sqlalchemy import text
    os.makedirs(C.RESULTS, exist_ok=True)
    with C.engine().connect() as c:
        rows = c.execute(text("SELECT label, kind, body FROM lt_results WHERE kind <> 'cron' ORDER BY id")).all()
    for label, kind, body in rows:
        path = os.path.join(C.RESULTS, f"frankfurt_{label}_{kind}.json")
        json.dump(body, open(path, "w"), indent=1)
        print(path)


def cmd_summary() -> None:
    from sqlalchemy import text
    with C.engine().connect() as c:
        rows = c.execute(text("SELECT label, kind, body FROM lt_results ORDER BY id")).all()
    for label, kind, b in rows:
        if kind == "exam":
            m = b["metrics"]
            print(f"{label:48s} {b['verdict']:18s} autosave p95 {m['autosave_p95_ms']} start p95 {m['start_p95_ms']} "
                  f"503 {m['rate_503_pct']}% lost {m['lost_answers']} left {m['in_progress_left']} "
                  f"MB down/student {b['bytes_per_student']['bytes_down'] / 1e6:.3f}")
        elif kind == "login":
            print(f"{label:48s} login {b['mode']:12s} {b['signed_in']}/{b['students']} {b['logins_per_s']}/s "
                  f"p95 {b['login']['p95_ms']} 503 {b['rate_503_pct']}%")
        else:
            print(f"{label:48s} {kind} {json.dumps(b)[:120]}")


def main(argv) -> None:
    if not argv:
        sys.exit(__doc__)
    c = argv[0]
    if c == "guard":
        cmd_guard()
    elif c == "seed":
        cmd_seed(int(argv[1]))
    elif c == "login":
        cmd_login(int(argv[1]), argv[2], float(argv[3]) if len(argv) > 3 else float(os.environ.get("LT_LOGIN_SPREAD_S", "600")))
    elif c == "exam":
        cmd_exam(int(argv[1]))
    elif c == "cron":
        cmd_cron()
    elif c == "fetch":
        C.guard(need_api=False)
        cmd_fetch()
    elif c == "summary":
        C.guard(need_api=False)
        cmd_summary()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
