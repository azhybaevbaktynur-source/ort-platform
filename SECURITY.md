# Security policy

## Reporting a vulnerability

Please report security problems **privately** through GitHub: open this repository's **Security** tab and choose
**Report a vulnerability** (GitHub private vulnerability reporting). Do not open a public issue, pull request or
discussion for a security problem, and do not include students' personal data in a report.

Please include what you found, the steps to reproduce it, and the impact you expect. We aim to acknowledge a report
within 3 working days and to tell you what we will do within 10 working days. We will credit you in the fix notes
if you want.

## Supported versions

Only the current `main` branch (what runs in production) is supported. Fixes are not back-ported.

## Scope

In scope:
- this repository's code: the FastAPI backend (`backend/`) and the Next.js frontend (`frontend/`);
- the production deployment of this code: authentication and sessions, authorization between students, teachers,
  organization admins and platform admins, exam integrity (answer keys, timers, attempts), personal data of
  students and parents, file uploads and image serving;
- secrets accidentally committed to this repository or its history;
- the GitHub Actions workflows in `.github/`.

Out of scope:
- denial-of-service or load testing against production, spam, social engineering, physical attacks;
- findings in third-party services we use (Vercel, Render, Neon, Cloudflare, email providers) unless caused by our
  configuration; report those to the vendor;
- reports from automated scanners without a demonstrated impact, missing security headers without an exploit,
  self-XSS, clickjacking on pages without sensitive actions.

Please test only with accounts you created yourself, never access or change other people's data, and stop and
report as soon as you see personal data that is not yours.

## Bounty

There is no bug bounty program. This is a small project; we are grateful for responsible reports.
