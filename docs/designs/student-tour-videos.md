# Student video tours with the mascot as guide

**Status:** approved in outline (2026-12-18): 9:16, the studio's male TTS voice; recording after Phase 1. Owner request 2026-12-18 (`../rules/PRODUCT_DECISIONS.md`, «Owner 2026-12-18»).
Storyboard of video 1: preview v3, section 8, https://claude.ai/artifact/GVCcMCSBtbjP68ZEyGZcfG.

## 1. Goal

Short videos that show a new student how to use BilimSpace: sign up, find and join a course, take a lesson, take a
mock test, move around the site, and (later) pay for Pro. Kyrgyz and Russian. The snow-leopard mascot is the guide.

## 2. Videos

| # | Title (ru) | Shows | Length | When |
|---|---|---|---|---|
| 1 | Регистрация | Google or e-mail code, name, exam choice, lands on «Обзор» | ≈ 60 s | after Phase 1 |
| 2 | Найти курс и вступить | catalogue by exam, join «ОРТ (на русском)»; join a teacher's course by code | ≈ 60 s | after Phase 1 |
| 3 | Как пройти урок | Уроки tab, video, text, «Проверь себя», what goes to «Повторение» | ≈ 90 s | after Phase 1 |
| 4 | Пробный тест | rules screen, timers, forward-only parts, result and scaled score | ≈ 75 s | after Phase 1 |
| 5 | Навигация | Сегодня · Уроки · Тесты · Повторение · Прогресс, language switch, install as app | ≈ 60 s | after Phase 2 |
| 6 | Pro и оплата | what Pro opens, paying, where the receipt is | ≈ 60 s | after Finik is live |

Recording waits for Phase 1, so the videos show the new design.

## 3. How they are made

1. **Screens:** a Playwright script drives the site at 390 × 844 (phone) with a demo student account and saves a
   screenshot plus the tap position at each step. It runs against a local or preview build with seeded demo data, never
   a real student's account.
2. **Composer:** the content studio's `scripts/anim.py` approach (`~/ort-content-studio`): narration per scene in one
   TTS request, beat times from pauses, frames drawn in code, ffmpeg. Added per step: tap ripple, slow zoom to the part
   that matters, subtitle bar, the mascot in a corner on a white area, pose by beat (hello intro, working steps,
   thinking tips, celebrating done).
3. **Voice:** Gemini TTS as in the studio (free tier), the studio's chosen **male** voice (the mascot is male), ru
   and ky; ky text checked by a native speaker.
4. **Output:** 1080 × 1920 MP4 (9:16) plus VTT subtitles per language; uploaded like lesson videos
   (`lesson-videos.md`).

## 4. Where they appear

- Landing «Как начать» strip (4 posters: videos 1–3 and 6).
- Help page (`/[lang]/help`), all videos.
- Once on a new student's «Обзор» as a dismissible card (video 1 or 3). One mascot per screen still applies to the
  page around the video.

## 5. Open questions for the owner

1. Decided 2026-12-18: vertical 9:16 only; TTS, male voice.
2. Who writes and checks the Kyrgyz narration: the studio language editor or the owner?
