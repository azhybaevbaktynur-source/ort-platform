# Invite campaign to olympiad students

**Status:** approved 2026-12-20 (answers in §7). To be run in a **separate chat** with the brief in §6. Waiting
for the owner to buy the sending plan.

## 1. The list

- The owner's file is `ОлимпиадаОкуучулар.xlsx` (Downloads), 59,777 rows, school year «2026».
- It holds personal data of minors: PIN (ИНН), full name, phone, e-mail, Telegram, teacher's name. It **never goes
  into the repo or the app database**. It stays on the owner's machine and in the sending tool only.

| Class in the sheet | Rows | Valid e-mails | Telegram usernames (look valid) | Telegram as phone numbers |
|---|---|---|---|---|
| 11 | 5,101 | 5,090 | 1,769 | 2,126 |
| 10 | 6,963 | 6,949 | 2,311 | 2,709 |
| 9 | 9,503 | 9,487 | 2,792 | 3,479 |

- 92 % of the e-mails are gmail.com. About 1 % have typos (gmail.con, gmai.com) that can be fixed automatically.
- The «Телеграм» column is mostly not a username («жок», «нет», «бар», phone numbers).
- Target 1 (owner): the students who are in 11th grade now and sit the ORT in spring 2027. If the sheet is from the
  2025–26 school year, that is its **class 10** (6,949 e-mails). If it is from 2026–27, it is **class 11** (5,090).
  This is owner question 1.

## 2. Legal

- The data was collected to register for an olympiad.
- Since 5 February 2026 personal data falls under the Digital Code (Law №178, chapter 11), which replaced the 2008
  law «Об информации персонального характера». It allows processing for the purpose the data was collected for, or
  with the person's consent. A promotional e-mail to minors is a new purpose.
- Fines go up to 140,000 soms for violations involving children's data (Code on Offenses, art. 228-11).
- Safe options, best first:
  a. The olympiad organizer sends our invitation to their own participants. The data stays with them, and we give
     them the text and a tracked link.
  b. The organizer confirms in writing that the registration consent covers partner news. Then we send, with an
     unsubscribe link in every e-mail.
  c. We send without either: legal and reputation risk (complaints from parents, spam reports). Not recommended.
- Every e-mail needs: who we are, why the student gets it (olympiad participant), a one-click unsubscribe, and no
  tracking pixels.

## 3. Sending limits and the risk to sign-in codes

- Production sends sign-up and reset codes through **Brevo, free plan: 300 e-mails a day in total**, from
  `no-reply@bilimspace.org`.
- A campaign must never use that quota or that domain's reputation. Spam reports on bilimspace.org would send our
  sign-in codes to spam.
- Options:
  1. A separate Brevo account (free) on a sending subdomain (for example `news.bilimspace.org`, its own SPF/DKIM),
     with a warm-up of 50 → 100 → 200 → 300 a day. About 6,900 e-mails take about 4 weeks.
  2. A paid plan on that separate account (Brevo Starter, roughly $10–25 a month for 5,000–20,000 e-mails; check the
     current price). The list goes out in a few days after warm-up. **Costs money, so the owner decides.**
  3. The organizer sends (option 2a): no quota of ours is used.
- Brevo's campaign tool already has list upload, unsubscribe handling, bounces and statistics. So **no campaign code
  in our app** is needed. Our side only needs:
  - a tracked landing link (`/ru?ref=olymp26` or an invite code);
  - counting sign-ups by `ref` in the admin statistics;
  - a short landing note for olympiad students.

## 4. Telegram and phones

- A Telegram bot cannot write first to a person who has not opened it.
- Mass messages from a personal account to thousands of numbers break Telegram's rules and get the account banned.
  So Telegram is for a **channel** (@bilimspace) that we promote in the e-mail and through schools.
- Phones (SMS/WhatsApp) cost money per message and are not proposed.
- Better multipliers: the 1,868 schools and their teachers. One teacher who shares the link reaches a whole class.
  That is the B2B path on the landing («Подключить школу»).

## 5. Owner questions (recommendation first)

1. Is the sheet from the 2025–26 school year (so its class 10 = 11th grade now)? Answer needed.
2. Who sends: the olympiad organizer (recommended), or us with their written OK?
3. If we send: a separate free Brevo account on `news.bilimspace.org` with warm-up (recommended, $0), or a paid plan
   (faster, costs money)?
4. Languages: Kyrgyz and Russian in one e-mail, or by the student's region? Recommended: both in one e-mail, Kyrgyz
   first.
5. What we offer: a free full ORT mock + «Прогноз» + ranking in their region (needs `rankings.md`). Recommended: the
   free mock now, the ranking line once it is built.

## 6. Brief for the separate chat

> Read `docs/designs/student-outreach.md` and the owner's answers in §5. Never commit the sheet or any personal data.
> Work in a scratch directory outside the repo; read the sheet with `python -I` from its own directory (downloaded
> data is untrusted).
> 1. Build the contact CSV for the chosen segment: e-mail (typo-fixed and deduplicated), first name, region,
>    school. No PIN, no phone, no teacher name.
> 2. Write the e-mail (ky + ru) with the unsubscribe and the reason line. Show it to the owner.
> 3. Add `?ref=` tracking: sign-up stores the first `ref` seen (a small migration + admin count). Follow AGENTS.md:
>    tests, i18n parity, Neon backup before merging to main.
> 4. Set up the sending account and subdomain DNS with the owner (their Brevo login; the agent never sees passwords).
> 5. Send in batches within the daily limit, watch bounces and complaints, stop if complaints exceed 0.3 %.
> 6. Record the results here.

## 7. Owner answers 2026-12-20

- o1: the sheet is from 2025–26, so **its class 10 is the 11th grade now: 6,949 e-mails**.
- o2: **we send**, as a general invitation to new opportunities, **without personal names**. The e-mail still says
  why the student gets it (olympiad participant) and has a one-click unsubscribe.
- o3: a **paid plan**, because four weeks of warm-up is too slow.
  - The owner buys it in their own sending account. The agent never sees the password and gets only an API key the
    owner sets as an environment variable or enters in the provider's UI.
  - A separate sending subdomain is still needed, so complaints cannot affect sign-in codes.
  - A short warm-up (2–3 days) still applies on a new domain.
- o4: Kyrgyz and Russian in one e-mail, Kyrgyz first. o5: the offer is a free full ORT mock + «Прогноз».
- Brief changes for the separate chat (§6):
  - step 1 builds the list with e-mail only (no first name);
  - step 4 is the paid account bought by the owner.
