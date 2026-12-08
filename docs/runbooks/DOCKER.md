# Docker image of the backend (portability insurance)

Production still runs natively on Render (`render.yaml` documents it). The image changes no behaviour: same
start command (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`), migrations and seeds still run in the app lifespan.

## Build and run locally
```bash
docker build -t ort-api backend
docker run --env-file ~/ort-api.env -p 8000:8000 ort-api     # env file lives OUTSIDE the repo
curl localhost:8000/health
```
Minimal env file for a scratch run: `DATABASE_URL=sqlite:////tmp/x.db`, `LMS_STORAGE_DRIVER=db`, `SECRET_KEY=<random>`.
Names of all variables: `backend/app/core/config.py` (and `render.yaml` for the core set).

## Moving to Fly.io or Cloud Run (in principle)
1. Build and push the image to the provider's registry.
2. Set the same env vars as secrets (DATABASE_URL points at Neon, R2 keys, SECRET_KEY...). The platform passes `PORT`; the image honours it.
3. One instance first (see `docs/archive/2026-12-03_PHASE_11_LOADTEST.md` for scale limits).
4. Check `/health` shows the commit, then update the frontend's API URL and CORS (`ALLOWED_ORIGINS`, `FRONTEND_URL`).
5. Re-verify `RATE_LIMIT_PROXY_HOPS` (`IP_CHAIN.md`): a different proxy chain changes the right value.

## What the image does not contain
`.env` files (excluded by `backend/.dockerignore`), tests, `venv`, local data and uploads, any secret, the frontend,
the database (Neon) and file storage (R2). With `LMS_STORAGE_DRIVER=local` files vanish with the container; use `r2`.
The container runs as a non-root user (uid 10001).
