# Restore drill report
Status: **passed 2026-11-02** (agent), on a dump of the backup branch restored to local Postgres, then migrated to head. That proves dump, restore, migrate and read. It is **not** a switch of production onto a Neon branch: nobody has rehearsed that step.

| Item | Result |
|---|---|
| Date | 2026-11-02 |
| Branch made from (time) | `backup-2026-11-02-before-phase11` (production at 2026-11-01 18:49 UTC) |
| Neon history window on this plan (from console) | Unknown: needs the owner to read it in the console |
| Alembic current equals head | Yes, `0018_phase11_indexes` |
| Row counts looked right | Yes: 16 users, 7 courses, 10 attempts, 909 attempt items, 304 question versions, 27 assets |
| Student read through local server | Yes, `GET /me/home` 200 |
| Time taken | Script 3.2 s; dump and restore under a minute |
| Attempt data unchanged by migrations | Yes: attempts, attempt items and grade events hash identical before and after |
| Local copy of production data | Deleted after the drill |
| Branch deleted afterwards | No: it is the backup before the Phase 11 deploy. It holds a branch-only role `rehearsal_p11` |

## Monthly drill from the off-vendor copy (B2)
Once a month (first Monday), the owner checks that the newest weekly backup (`BACKUP.md`) can be read and restored.
About 10 minutes, no network use by the script, nothing goes to production.

1. B2 → Buckets → `ort-backup-…` → Browse Files → `db/` → newest `ort-<date>-<hash>.dump.age` → Download.
2. Make an empty local database (PostgreSQL 18; `brew install postgresql@18 age` once):
   `createdb -T template0 -E UTF8 ort_drill`
3. Run (the identity file is the private key from the password manager; save it to a file only for this run):
   ```bash
   DRILL_DATABASE_URL='postgresql+psycopg2://<you>@127.0.0.1:5432/ort_drill' backend/venv/bin/python \
     scripts/restore_drill.py --from-dump ~/Downloads/ort-<date>-<hash>.dump.age --identity <path>/ort-backup.key \
     --pg-bin /opt/homebrew/opt/postgresql@18/bin
   ```
   It decrypts into a private temp dir, restores (`--no-owner --no-acl`, extensions that are not installed locally
   are skipped and named), deletes the plaintext, runs `alembic upgrade head`, then the same checks as above
   (head, row counts, one student read). It refuses a non-local host or a database that is not empty.
4. `RESULT: PASS` → add a row below. Then `dropdb ort_drill`, delete the downloaded file and the key file.

| Date | Backup file (date part) | Result | Row counts (users / courses / attempts) | Who |
|---|---|---|---|---|
| 2026-12-03 | synthetic seed at `0035`, throwaway key (round-trip test, no production data) | PASS: decrypt, restore 1.6 s, upgrade to `0036`, `/me/home` 200 | 5 / 3 / 0 | agent |
| 2026-12-04 | `ort-2026-12-03-08aaa1883a34` (first production backup) | PASS in 4.9 s: decrypt, restore 1.1 s, head `0036_course_videos`, student `GET /me/home` 200; `pg_session_jwt` skipped (not installed locally) | 26 / 15 / 23 (organizations 4, enrollments 48, assessments 223, attempt items 1707, grade events 0, assets 409, bank questions 2206, question versions 2222) | owner (key file from the laptop; matches the password-manager copy) |
