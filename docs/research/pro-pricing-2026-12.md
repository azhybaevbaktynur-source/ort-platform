# Pro price per month: costs, market, recommendation (2026-12-18)

**Status:** proposal for the owner (prices are set in Админ-панель → Доступ → Настройки; production has none yet).
Sources and arithmetic: official pricing pages read 2026-12-18, rate 1 USD = 87.45 KGS (NBKR). The full research
notes (with links) were written outside the repo; the figures below are their summary.

## 1. What one paying student costs us

| Item | Per student per month | Note |
|---|---|---|
| Servers, database, storage, e-mail (no AI) | under 1 som | almost all costs are fixed per month, not per student |
| Finik QR fee | 2 % of the price | Finik FAQ; cards from 4 % |
| AI tutor on Claude Haiku 5.5, heavy use (20 questions a day) | ≈ 24 som | $0.28 with caching |
| AI tutor on Claude Sonnet 5.5, heavy use | ≈ 478 som | $5.46; needs a monthly question cap |
| AI tutor on Claude Opus 5.5, heavy use | ≈ 955 som | more than a 990-som price |
| AI support assistant (a few messages) | under 4 som | negligible |

## 2. Fixed monthly costs

| Scale (active students) | Infrastructure | + Claude Max for development ($100) |
|---|---|---|
| launch, ≈ 500 | ≈ $35 (3,000 som) | ≈ $135 (11,800 som) |
| ≈ 2,000 | $90–170 (7,900–14,600 som) | $190–270 (16,600–23,400 som) |
| ≈ 6,000 | $250–360 (21,800–31,500 som) | $350–460 (30,500–40,200 som) |

Today only Cloudflare Workers ($5) is paid; Render Starter ($7) and Neon Launch (~$15–20) were declined on 2026-12-13
and are the first upgrades when real traffic comes. Not counted: content, team time, marketing, legal, the ИП's tax.

## 3. Break-even (paying students, after the 2 % fee)

| Fixed costs | 490 som | 790 som | 990 som | 1,490 som |
|---|---|---|---|---|
| launch + Claude Max (11,800 som) | 25 | 16 | 13 | 9 |
| 2,000 scale + Max (23,400 som) | 49 | 31 | 25 | 17 |
| 6,000 scale + Max (40,200 som) | 84 | 52 | 42 | 28 |

With a Haiku tutor these grow by 1–5 %; with an uncapped Sonnet tutor a 490-som price never breaks even.

## 4. Market (Kyrgyzstan, ORT preparation)

- Group courses: 3,000–7,500+ som a month (Эклектика from 3,000 in person; Highlight online from 7,500).
- One-time video courses and apps: ≈ 1,750–4,500 som (BilimAL 4,500 per course; Evogis app $19.99 once).
- Free: ЦООМО's «Булак» app and testing.kg videos. One ORT sitting costs 470 som.
- No local online ORT subscription with a public monthly price was found.

## 5. Recommendation

1. **Without AI (now):** **1 месяц 790 сом**, **3 месяца 1 990 сом** (≈ 663 a month), **сезон 3 490 сом** (to the
   end of the ORT season; set the season end too). Well under any course or tutor, near the price of one-time video
   courses, below the 990 in the old design so a parent decides quickly; break-even is 16–52 paying students
   including the Claude Max subscription.
2. **With an AI tutor later:** keep the same Pro price with a Haiku-class tutor and a fair-use cap (≈ 24 som a
   student at heavy use). A stronger model (Sonnet-class) only as a separate «Pro + AI» at about **1 490 сом** with a
   monthly question cap (for example 150 questions ≈ 120 som of cost), never unlimited.
3. **First test payment:** set the prices above, then pay the cheapest plan once (docs/designs/finik-payments.md §5).
   For a cheaper test, a temporary 10-som price can be set for one plan and changed back after the test.
4. Revisit after the first 100 payers with real numbers (conversion by price, actual AI and database usage).
