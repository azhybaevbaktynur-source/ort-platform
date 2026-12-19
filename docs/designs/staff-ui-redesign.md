# Staff UI redesign (teacher, organization admin, platform admin)

**Status:** planned (owner 2026-12-19); to be done in a new chat. Afterwards return to the landing
(`landing.md`): its «Учителям и репетиторам» and «Школам и учебным центрам» cards and the teacher section must show
these real, redesigned pages instead of mockups.

## 1. Why

The student area was redesigned (brand rework Phase 1 + 2, `brand-rework.md`, live since 63d89683). Phase 1 changed
the tokens everywhere (Onest, Лазурит #0369da, `slate` = zinc, Phosphor in shared marks), but the teacher, organization
admin and platform admin pages keep their old layouts (AppHeader, old cards, lucide icons, older spacing). The owner
wants them audited and redesigned in the same language before they appear on the landing.

## 2. Steps

1. **Audit** every staff page at 1440 and 375 (ru): teacher (`/[lang]/courses` as teacher, course page, modules, grades,
   assignments and grading, quiz editor, bank, people, analytics, settings), organization admin (`/[lang]/org/[orgId]`
   and teachers, courses, departments, analytics, roster import, shared banks, settings), platform admin
   (`/[lang]/admin/**`). Check against `../rules/UI_CONTRACT.md` (where it applies to staff), `../rules/UX_GUIDELINES.md`
   and the brand rules in `brand-rework.md` §1 (white canvas, zinc, Лазурит only for actions/active/links, Phosphor,
   icon rule, no grey boxes as decoration, sentence case, no arrows after button text). Write findings into §3 here.
2. **Redesign** what is needed (design first as a preview artifact, owner approval, then build in slices with e2e and
   the UX check at 375 / 1440 / 1920 ru). Use the architect agent for the hard parts (navigation, gradebook, editor).
3. **Landing:** replace the «Для кого» teacher and school mockups and the teacher section with real screens of the
   redesigned pages (`landing.md` §2 items 4 and 8).

## 3. How to get screenshots quickly

A worktree `~/ort-wt-audit` (branch `staff-audit`, off lms 7abdbd25) holds an uncommitted temporary spec
`frontend/e2e/zz-staff-audit.spec.ts` that signs in the seeded teacher (`seed().landing.teacher`, «Гулзат Мамбетова»,
two courses with modules, assignments, a quiz result and a hand-in), the organization admin (`seed().org_admin`,
«Лицей») and the platform admin (`seed().admin`) and saves full-page PNGs to `/tmp/staff_audit/`. Run it on a build
copy (AGENTS.md §5):

```bash
rsync -a --exclude node_modules --exclude .next ~/ort-wt-audit/frontend/ /tmp/agy_fe_audit/ && ln -s ~/ort-platform/frontend/node_modules /tmp/agy_fe_audit/node_modules
cd /tmp/agy_fe_audit && NEXT_PUBLIC_API_URL=http://127.0.0.1:8765 npm run build
cd ~/ort-wt-audit/frontend && E2E_WEB_DIR=/tmp/agy_fe_audit E2E_DIR=/tmp/ort_e2e_audit \
  E2E_PYTHON=~/ort-platform/backend/venv/bin/python npx playwright test e2e/zz-staff-audit.spec.ts --project=default
```

Remove the worktree after the work (keep the branch only if it carries commits).

## 4. Findings

«Before» screenshots (2026-12-19, lms 7abdbd25, seeded e2e data): `../screens/staff-audit-2026-12/before/`
(t-* teacher, o-* organization admin, a-* platform admin; 1440, and 375 for the home/course/grades pages).
Findings: to be written by the audit.
