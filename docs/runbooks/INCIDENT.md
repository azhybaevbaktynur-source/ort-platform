# Incident
**First 5 minutes**
1. Is `/health` up? (`https://ort-platform-w77q.onrender.com/health`, allow 90 s for a cold start.) Is `/ru/login` up?
2. Open the GitHub issue "Uptime: site check failed" if the schedule raised one.
3. Render logs: JSON lines. 5xx and requests over 1 s are always logged; find `request_id` and `route`. Logs hold no email, IP, query string or answers.
4. Recent deploy? If yes and it matches the start time, roll back (`ROLLBACK.md`) first, investigate later.

**During an exam**
- Open attempts are never stopped by the privacy gate; autosave and submit stay allowed.
- If the server is slow, do not restart it while students are saving unless it is down: acknowledged answers are in the database, a restart drops only in-flight requests.
- Tell the teacher in plain words: what is affected, since when, what to do (wait or reload).

**After**
- Write 5 lines: what happened, when, impact, cause, fix. Add to `docs/rules/PRODUCT_DECISIONS.md` if a rule changes.
- If personal data may have leaked: tell the owner at once and follow the section "Personal data incident" below (72-hour clock).
- Rotating `SECRET_KEY` logs everyone out; use `SECRET_KEY_PREVIOUS` to roll without logging out.
- Two-step login (S1) keys come from `SECRET_KEY` too. Keep `SECRET_KEY_PREVIOUS` until every platform admin has signed in once with a code (that re-encrypts their secret with the new key), then each admin makes new recovery codes on `/admin/security`: old recovery codes stop working when the previous key is removed. An admin who lost their phone and recovery codes: `python make_admin.py --reset-2fa <email>` (ends their sessions; they set it up again on the next admin visit). A stolen admin session: another admin uses "End sessions" on the user page, or the admin uses "End all my sessions".
- Activation codes (S3) are hashed and sealed with keys from `SECRET_KEY` too. With `SECRET_KEY_PREVIOUS` still set to the old key, run `cd backend && python -m app.lms.access.rekey` once (re-seals and re-hashes every code with the new key; prints counts only, exit 1 if a code opens with neither key); only then remove `SECRET_KEY_PREVIOUS`.

---

## Personal data incident: 72-hour regulator notice (Digital Code Art. 63)

**Draft: the lawyer confirms.** Like the privacy texts (`docs/state/LAUNCH_CHECKLIST.md`, "Draft: awaiting legal review"), this
section follows our reading of the Digital Code (Law No. 178 of 2025-07-31), as summarised in
`docs/archive/2026-12-03_PLATFORM_STRATEGY.md` §4.3. A lawyer must confirm it before launch.

**What counts.** Any incident that affects users' rights or the platform's digital resilience. Examples: a leak or
loss of personal data (emails, names, ages, answers, results, parent links), someone gets into an account or an admin
panel without the right, a vendor tells us about a breach on their side, data is deleted or changed by mistake and
cannot be restored. If unsure, treat it as an incident and let the owner decide.

**The clock.** 72 hours start at **discovery**: the moment anyone on our side (owner or agent) first learns about it,
or a vendor tells us. Not when the incident started. Write the discovery time in UTC and Bishkek time (UTC+6).

**Who decides.** The owner. The agent prepares facts, numbers and drafts; the owner decides whether to notify, signs
and sends. The agent never sends a notice by itself.

**Processors.** Our vendors (Render, Neon, Cloudflare, Brevo, Google, Sentry, Backblaze) process data for us.
Art. 63 says a processor must tell us within **48 hours**. Their DPAs may say "without undue delay" instead: the lawyer
checks each DPA. When a vendor tells us, our 72 hours start then.

### Steps

**Hour 0 (now)**
1. Write the discovery time and who found it in the incident record (table below).
2. Tell the owner at once (phone: `<owner phone>`), even at night.
3. Stop the damage: close the hole (revert the deploy, `ROLLBACK.md`), end sessions, rotate the leaked key (see
   "After" above for `SECRET_KEY`), disable the account. During an exam, keep open attempts working if you can.
4. Keep evidence: do not delete logs. Copy the relevant Render log lines (they hold no email, IP or answers) and the
   audit log entries. If data was changed, create a Neon branch now (it freezes the current state).

**By 24 hours**
1. Find the scope: which data, which users, since when, is it still going on. Count affected users with a read-only
   query (count only, never export the list into chat or a commit).
2. Split the count: students under 14, students 14-17, adults, teachers. Parents must be told about children.
3. The owner decides: notify the regulator (default: yes, if personal data of any user was exposed or lost).
4. Fill the regulator notice draft (template 1). Fill the user notice (template 2).

**By 72 hours**
1. Send the notice to the **State Agency for Personal Data Protection** under the Cabinet of Ministers (dpa.gov.kg).
   **Check the current submission channel on dpa.gov.kg** (form, email or letter) at the time of the incident. Do not
   guess an address.
2. If some facts are still unknown at 72 hours, send what is known and say that an update follows (the lawyer
   confirms this practice). Send the update when the facts are known.
3. Tell affected users, and parents of affected children, directly (email, plus a notice in the app). The Code does
   not clearly require this. Do it anyway: parents' trust matters more than the fine.
4. Keep a copy of everything sent, with the date and time.

**After**
- Finish the incident record. Write the 5-line summary (what, when, impact, cause, fix).
- Add a test or a control so it cannot happen the same way again.
- Not notifying the regulator is an offence (since 2025-11-23, secondary source). The regulator keeps a public
  register of incidents.

### What the regulator notice must contain (Art. 63, as summarised in the strategy §4.3)

1. Description of the incident: what happened, when, how it was found.
2. Number of users affected (and which kinds of data).
3. Contact person for the regulator.
4. Likely consequences for the users.
5. Measures taken and planned.

### Incident record (template)

Copy into a private note or a private issue. Never put personal data of users into the public repo.

| Field | Value |
|---|---|
| Incident id | `INC-YYYY-MM-DD-1` |
| Discovered at (UTC / Bishkek) | |
| Discovered by | owner / agent / vendor (which) / user report |
| Started at (best estimate) | |
| What happened | |
| Data involved | emails / names / birth year / answers / results / parent links / other |
| Users affected (count) | total; under 14; 14-17; adults; teachers |
| Still going on? | yes / no, since |
| Containment done (time) | |
| Owner told (time) | |
| Decision to notify (time, by) | |
| Regulator notice sent (time, channel) | |
| Users and parents told (time, how) | |
| Vendor ticket number | |
| Root cause | |
| Fix and prevention | |
| Closed at | |

### Template 1: notice to the regulator (Russian)

> В Государственное агентство по защите персональных данных при Кабинете Министров Кыргызской Республики
>
> **Уведомление об инциденте** (статья 63 Цифрового кодекса Кыргызской Республики)
>
> 1. Оператор: `<юридическое название>`, `<ИНН>`, `<адрес>`. Сервис: `<название платформы>`, `<адрес сайта>`.
> 2. Дата и время обнаружения инцидента: `<дата, время, часовой пояс>`. Предполагаемое начало: `<дата, время>`.
> 3. Описание инцидента: `<что произошло, как обнаружено>`.
> 4. Затронутые данные: `<виды данных: адрес электронной почты, имя, год рождения, результаты тестов и т. п.>`.
> 5. Количество затронутых пользователей: `<число>`, из них несовершеннолетних: `<число>`.
> 6. Возможные последствия для пользователей: `<описание>`.
> 7. Принятые меры: `<что сделано и когда>`. Планируемые меры: `<что будет сделано и к какому сроку>`.
> 8. Уведомление пользователей: `<сделано / будет сделано, когда и как>`.
> 9. Контактное лицо: `<ФИО>`, `<должность>`, `<телефон>`, `<email>`.
>
> `<Если сведения неполные: Дополнительные сведения будут направлены до <дата>.>`
>
> `<Дата>` `<Подпись>`

### Template 2: notice to users and parents

**Kyrgyz**

> Тема: `<платформанын аталышы>`: сиздин маалыматыңыз боюнча маанилүү билдирүү
>
> Саламатсызбы, `<аты>`!
>
> `<дата>` күнү биз `<платформанын аталышы>` платформасында окуяны байкадык: `<эмне болду, жөнөкөй сөз менен>`.
> Ага сиздин (же балаңыздын) төмөнкү маалыматтарыңыз тиешелүү болушу мүмкүн: `<маалыматтардын түрлөрү>`.
> Сырсөздөр ачык түрдө сакталбайт (хэш түрүндө гана). `<Эгер туура болсо гана калтырыңыз.>`
>
> Биз эмне кылдык: `<көрүлгөн чаралар>`.
> Сиз эмне кылсаңыз болот: `<мисалы: сырсөздү алмаштырыңыз; шектүү каттарга жооп бербеңиз>`.
>
> Бул окуя тууралуу Персоналдык маалыматтарды коргоо боюнча мамлекеттик агенттикке кабарладык.
> Суроолоруңуз болсо, жазыңыз: `<байланыш дареги>`.
>
> Кечирим сурайбыз. `<платформанын аталышы>` командасы

**Russian**

> Тема: `<название платформы>`: важное сообщение о ваших данных
>
> Здравствуйте, `<имя>`!
>
> `<дата>` мы обнаружили инцидент на платформе `<название платформы>`: `<что произошло, простыми словами>`.
> Он мог затронуть следующие данные вас (или вашего ребёнка): `<виды данных>`.
> Пароли не хранятся в открытом виде (только в виде хеша). `<Оставьте, только если это верно.>`
>
> Что мы сделали: `<принятые меры>`.
> Что можете сделать вы: `<например: смените пароль; не отвечайте на подозрительные письма>`.
>
> Мы сообщили об инциденте в Государственное агентство по защите персональных данных.
> Если у вас есть вопросы, напишите нам: `<контактный адрес>`.
>
> Приносим извинения. Команда `<название платформы>`

**English**

> Subject: `<platform name>`: important notice about your data
>
> Hello `<name>`,
>
> On `<date>` we found an incident on `<platform name>`: `<what happened, in plain words>`.
> It may affect the following data of you (or your child): `<kinds of data>`.
> Passwords are never stored in plain form (only as a hash). `<Keep only if true.>`
>
> What we did: `<measures taken>`.
> What you can do: `<for example: change your password; do not answer suspicious emails>`.
>
> We have reported the incident to the State Agency for Personal Data Protection.
> If you have questions, write to us: `<contact address>`.
>
> We are sorry. The `<platform name>` team

### Vendor contact sheet

Support paths and status pages as known on 2026-12-03. **check** = not confirmed; open it once before launch and fix
this table. Account logins are in the owner's password manager, never here.

| Vendor | What it holds for us | Support (where to open a ticket) | Status page |
|---|---|---|---|
| Render | backend API, logs, env secrets | Render dashboard, Help / Contact support (check) | https://status.render.com |
| Neon | the database and its history | Neon console, Support (paid plans; Free has community support) (check) | https://neonstatus.com |
| Cloudflare | frontend (Worker `ort-web`, rollback: `CUSTOM_DOMAIN.md` "Rollback"), R2 files and images, DNS and the domain `bilimspace.org` | Cloudflare dashboard, Support (check) | https://www.cloudflarestatus.com |
| Brevo | email sending (addresses, message logs) | Brevo app, Help / contact support (check) | status.brevo.com (check) |
| Google Cloud | Google sign-in (OAuth client) | Google Cloud Console, Support (check) | https://status.cloud.google.com (check) |
| GitHub | code, CI, uptime and maintenance workflows, secrets | https://support.github.com | https://www.githubstatus.com |
| Backblaze | encrypted database dumps (when set up) | Backblaze help center, submit a request (check) | https://status.backblaze.com |
| Sentry | error reports (only when `SENTRY_DSN` is set) | Sentry, Help / Contact support (check) | https://status.sentry.io |
