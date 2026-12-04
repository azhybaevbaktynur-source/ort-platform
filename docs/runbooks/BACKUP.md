# Off-vendor backup (weekly, encrypted, Backblaze B2)

**What runs.** `.github/workflows/backup.yml`, Sundays 02:00 UTC and on demand (Actions → Backup → Run workflow).
PostgreSQL 18 `pg_dump -Fc` from Neon production (read-only role, direct host) is piped into `age` (encrypted to the
owner's public key) and uploaded to B2 as `db/ort-<UTC date>-<12 hex of sha256>.dump.age`. The log shows only the
size and sha256 of the encrypted file. The plaintext never touches the runner disk; the private key never touches
GitHub. Until every secret and variable below is set, the job ends green with a "Backup skipped" notice.
Cost $0: B2 gives 10 GB free; the DB is about 25–42 MB. Neon Free egress is 5 GB/month, so the job warns above
500 MB; go daily only after a paid Neon plan (PLATFORM_STRATEGY §3.8). Restore check: `RESTORE_DRILL.md`, monthly.

## Owner's one-time setup

**1. Backblaze B2**
1. backblaze.com → Sign up for B2 Cloud Storage. On the sign-up form choose **Region: EU Central** (the region is
   per account and cannot be changed later). Turn on two-factor login (My Settings → Security).
2. B2 Cloud Storage → Buckets → **Create a Bucket**: name `ort-backup-<random word>`, Files in Bucket **Private**,
   Default Encryption **Enable**, Object Lock **Disable** → Create. Note the **Endpoint** on the bucket card
   (`s3.eu-central-003.backblazeb2.com`).
3. On the bucket card → **Lifecycle Settings** → *Use custom lifecycle rules* → File Name Prefix `db/`,
   Days Till Hide `56`, Days Till Delete `1` → Update. That keeps the last 8 weekly copies (file names are unique,
   so "keep prior versions" would never apply).
4. Application Keys → **Add a New Application Key**: name `ort-backup-ci`, Allow access to Bucket: the bucket above,
   Type of Access **Write Only**, File name prefix `db/`, no duration → Create. Copy `keyID` and `applicationKey`
   now (shown once). Write Only means CI can add files but cannot read or delete them. If the upload ever fails with
   AccessDenied, make the key with the b2 CLI instead: `b2 key create --bucket <bucket> --name-prefix db/
   ort-backup-ci listBuckets,listFiles,readFiles,writeFiles` (still no `deleteFiles`).

**2. age key (on the owner's machine, never on GitHub)**
`brew install age` → `age-keygen -o ort-backup.key`. It prints `Public key: age1...` (a long post-quantum key is
fine). Save `ort-backup.key` in the password manager **and** one offline copy (USB stick in a drawer). Without it the
backups cannot be read by anyone, including us. Delete it from Downloads/Desktop afterwards.

**3. Neon read-only role** (Neon console → project → branch **production** → SQL Editor, database `neondb`):
```sql
CREATE ROLE backup_ro WITH LOGIN PASSWORD '<owner chooses: 20+ random characters>';
GRANT pg_read_all_data TO backup_ro;
```
Checked on 2026-12-03 from the catalog: `neon_superuser` holds `pg_read_all_data` WITH ADMIN OPTION, so the grant
works; `pg_read_all_data` covers SELECT on all tables and sequences and USAGE on schemas. Nothing else is needed:
there are no large objects and no row-level security; the `pg_session_jwt` extension is dumped as one
`CREATE EXTENSION` line. Test: connect as `backup_ro`, `SELECT count(*) FROM users;` works and `DELETE FROM users;`
fails with "permission denied".
URL: Neon → Connect → role `backup_ro`, **Connection pooling off** → copy. The host must NOT contain `-pooler`
(`postgresql://backup_ro:<password>@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require`).
The workflow refuses a `-pooler` host.

**4. GitHub** → repository → Settings → Secrets and variables → Actions:
- *Secrets* tab → New repository secret: `BACKUP_DATABASE_URL` (the URL above), `B2_KEY_ID`, `B2_APPLICATION_KEY`.
- *Variables* tab → New repository variable: `BACKUP_AGE_RECIPIENT` (the `age1...` public key),
  `BACKUP_B2_BUCKET` (bucket name), `BACKUP_B2_ENDPOINT` (`s3.eu-central-003.backblazeb2.com`, `https://` optional). The region in it must be
  `eu-central-…`: a `us-…` or `us-east-…` endpoint means the B2 account was created in a US region (fixed per account).
- Then Actions → Backup → Run workflow (branch `main`); expect "uploaded: db/ort-…" and the file in B2 → Browse Files.

## Live since 2026-12-03
Owner's account: bucket `ort-backups`, endpoint `s3.us-east-005.backblazeb2.com` (**US East**: the owner kept it; the
files are age-encrypted), lifecycle `db/` 56 + 1 days, write-only key. First run (workflow_dispatch on `lms`, run
47129926664): dump 2,552,522 bytes encrypted, `db/ort-2026-12-03-08aaa1883a34.dump.age`. The CI key is write-only, so
only the owner can see or download files (B2 → Browse Files). The workflow trims whitespace from pasted keys (a pasted
newline gave `SignatureDoesNotMatch` on the first try).

**Restore drill from B2 passed 2026-12-04** (owner, real production backup): `RESTORE_DRILL.md` table. Next drill: first
Monday of January 2027.

## When it fails
The run is red and GitHub emails the owner. Common causes: Neon password rotated (update the secret), B2 key deleted,
the public key variable changed, or Neon suspended for egress (see `INCIDENT.md`). Re-run with Run workflow.
Rotate the B2 key and the Neon role password once a year or after any suspected leak.

**Next step (not done yet):** copy R2 objects to B2 too (`rclone copy`, PLATFORM_STRATEGY §3.8).
