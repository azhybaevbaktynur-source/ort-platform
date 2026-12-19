# Finik QR payments for Pro

**Status:** built 2026-12-18 (branch `finik`, migration `0046_payments`); off for everyone until the platform admin adds
accounts in Admin → Services → «Включение функций» → «Онлайн-оплата». Implements `subscription.md` §9 for Finik.
Owner request 2026-12-18 (`../rules/PRODUCT_DECISIONS.md`, «Owner 2026-12-18, Finik»).

## 1. Flow

1. `/pro`: when the server says `pay_online` (offer) and the chosen plan has a price, the student sees «Оплатить N сом».
2. `POST /me/pro/checkout {plan, lang}` → a `payments` row (`created`) at the owner's current price → Finik
   `POST /v1/payment` (CardType `FINIK_QR`, fixed `Amount`, our `PaymentId` = the row id, `RedirectUrl` =
   `/{lang}/pro/payment?id=…`, `Data.accountId`, `Data.webhookUrl`) → Finik answers 302 to its QR page → row `pending`,
   the browser goes there.
3. The student pays the QR in any bank app. Finik calls `POST /api/v1/webhooks/finik` (only for a successful payment,
   at least once, retried until 200).
4. The webhook, after the checks of §3, adds one `access_passes` row (`source='payment'`, `plan`), marks the row `paid`
   with `pass_id`, writes audit `access.payment`; one transaction.
5. `/pro/payment?id=…` asks `GET /me/pro/payments/{id}` every 3 s for 2 minutes and shows paid / waiting / review /
   failed. The webhook, not this page, grants Pro: a late webhook still opens Pro.

Finik has no status endpoint for Web SDK payments (docs read 2026-12-18), so the webhook is the only source of truth.

## 2. Settings (Render env only; never in the repo)

`FINIK_BASE_URL` (one of `https://api.acquiring.averspay.kg`, `https://beta.api.acquiring.averspay.kg`; anything else
turns payment off), `FINIK_API_KEY`, `FINIK_ACCOUNT_ID`, `FINIK_PRIVATE_KEY` (our RSA key, PEM, `\n` escapes allowed),
`FINIK_WEBHOOK_PUBLIC_KEY` (Finik's key for the chosen environment), `FINIK_WEBHOOK_URL`
(`https://api.bilimspace.org/api/v1/webhooks/finik`). Missing or invalid → `pay_online` false, checkout 403, webhook
401. `LMS_PAYMENTS` = `off` (kill switch) | `allowlist` (default) | `on`; the admin's stored mode wins unless env is
`off`. Local keys may sit in the gitignored `.secrets/`; the app never reads files for them.

## 3. Security rules

- **Signature**: Finik's canonical string (lowercase method, path, `host` + sorted `x-api-*` headers, sorted query,
  top-level-sorted JSON), RSA-SHA256 PKCS#1 v1.5, Base64. Implemented on `cryptography` and checked byte for byte
  against Finik's reference `python-authorizer` (identical strings and signatures); the git dependency is not used.
- **Webhook trust**: signature with `FINIK_WEBHOOK_PUBLIC_KEY` over OUR host and path from `FINIK_WEBHOOK_URL` (never
  the request's Host header); the body line is Finik's documented form (top-level-sorted JSON) or, failing that, the
  raw bytes as sent (the same parsed object is acted on either way); `x-api-timestamp` ASCII digits within ±5 minutes;
  body at most 64 KB (refused before parsing); per network 600 an hour. Anything else: 401 and no change.
- **The key is Finik's, not ours**: every Finik merchant's webhooks carry the same signature key, so a valid signature
  only proves Finik sent it. `data.accountId` must be present and equal `FINIK_ACCOUNT_ID`, else review (otherwise
  another merchant could pay their own QR carrying our PaymentId; security review 2026-12-18, HIGH-1).
- **Money checks**: status `succeeded` (case-insensitive); `fields.paymentId` (or `transactionId`) is one of our rows;
  `amount` is present and exactly the row's `amount_kgs`; `data.accountId` is ours; the account is not deleted; the
  payment comes within 24 h of checkout (an old QR keeps an old price); a season plan still adds time. A signed webhook
  failing a money check grants nothing: the row becomes `review` (`review_reason` amount | account | user_deleted |
  stale | season_ended), audit `access.payment_review`, an error log for Sentry; the admin checks Finik's cabinet. A
  `failed` row stays payable (our call may have timed out after Finik had created the QR).
- **Idempotency**: user row lock then payment row lock (S3 §7.2 order); a `paid`/`review` row answers `duplicate`; one
  Finik `transactionId` settles one row (unique per provider).
- **Prices**: only the owner's setting (Admin → Доступ → Настройки); a plan without a price cannot be bought; no
  default prices in code. Checkout refuses a purchase that would make Pro last over 400 days.
- **Redirect**: the browser is sent only to an https `*.finik.kg` address (server and client both check).
- **Who**: rollout switch, never a test student (Student view); checkout 10 an hour per person; status only for the
  payment's owner (404 otherwise).
- **Privacy**: nothing about the payer is stored (no card, phone, name); the row stays as a revenue record pointing
  at the tombstone when the account is deleted; exported in the data export (plan, amount, status, dates).

## 4. Not built (later)

- Admin list of payments and refunds (#11 sales view): today the person page shows the pass (source «оплата») and the
  audit log shows `access.payment` / `access.payment_review`.
- A sweep for `pending` rows (Finik offers no status query); they are harmless (no pass without a webhook).
- Recurring payments (Finik QR is pay-once).

## 5. Go-live checklist

1. Neon backup branch, deploy (migration 0046), `/health` commit.
2. Admin → Services → «Онлайн-оплата»: «Только список» with the owner's account.
3. Owner pays the cheapest plan once on production; check: Pro active, payment `paid`, audit `access.payment`,
   Finik cabinet shows the money.
4. Then «Для всех».

## 6. Results

- 2026-12-18: 43 backend tests (`tests/lms/test_finik_payments.py`): signing vector, config, checkout, every refusal
  path of the webhook, review cases, replays, one transaction per payment, status owner-only, the switch; Postgres:
  8 parallel copies of one webhook give one pass (`test_pg_concurrency_payments.py`); e2e `pro-payment.spec.ts`
  (stubbed Finik) at 375/1440/1920. Signer cross-checked byte for byte against Finik's `python-authorizer`.
- 2026-12-18 security review (Fable, read-only): HIGH-1 account check fail-closed; MEDIUM-1 24 h payable window;
  MEDIUM-2 raw-body signature fallback; LOW-1 season → review; LOW-2 ASCII digit checks; LOW-4 config parsed once.
  LOW-3 (export) was a false alarm (`_cols` adds the registry's exported columns); LOW-5 kept by design (above).
- **To confirm with the first real payment**: Finik's webhook carries `data.accountId` (else every payment goes to
  review: then compare with the Finik cabinet and adjust), the signature form, and the QR page host `*.finik.kg`.
- 2026-12-20 first real payment (owner, student account, 1 month at a test price of 10 som; checkout 16:30 UTC,
  webhook 16:32 UTC): payment `paid`, pass `source=payment` for 30 days, audit `access.payment`. So the QR host passed
  the `*.finik.kg` check, the webhook signature verified (which form is not logged), and `data.accountId` matched ours.
  Found: Finik appends `?paymentId=…&…` to `RedirectUrl` verbatim, so our `?id=<uuid>` arrived as
  `id=<uuid>?paymentId=<uuid>` and the return page said «Ссылка на платёж неполная» although the payment had
  succeeded. Fixed: the page takes the uuid at the start of `id`, else `paymentId` (e2e covers Finik's link shape).
