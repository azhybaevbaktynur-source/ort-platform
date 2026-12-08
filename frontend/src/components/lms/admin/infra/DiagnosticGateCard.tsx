"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ClipboardCheck, XCircle } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { contentLinksLine } from "@/lib/lms/contentLinks";
import { getDiagnosticGate, setOwnerPhoneOk, type DiagnosticGate, type GateCheck, type GateCourse } from "@/lib/lms/diagnosticGate";
import { pickLocalized } from "@/lib/lms/localized";
import type { Lang } from "@/lib/lms/types";
import { formatDateIntl } from "@/lib/format";
import { OrgError } from "@/components/lms/org/OrgUi";
import { Badge, Card, Checkbox, LoadingState } from "@/components/ui";

/** Admin -> Services: «Диагностика: готовность» (DIAGNOSTIC_ONBOARDING_DESIGN C.11). One row per exam course with the
 *  five go-live checks and the counts behind them, the block funnel and the switch state. It never turns the
 *  diagnostic on: the only thing it writes is the owner's dated phone-journey check. */
export function DiagnosticGateCard() {
  const { lang, t } = useTranslation();
  const [gate, setGate] = useState<DiagnosticGate | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setGate(await getDiagnosticGate());
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const toggle = async (course: GateCourse, ok: boolean) => {
    setBusy(course.course_id);
    setError(null);
    try {
      const row = await setOwnerPhoneOk(course.course_id, ok);
      setGate((g) => (g ? { ...g, courses: g.courses.map((c) => (c.course_id === row.course_id ? row : c)) } : g));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  const flag = gate?.flag;
  const flagLabel = flag ? t(`infra.diagGate.flag.${flag.mode === "allowlist" || flag.mode === "on" ? flag.mode : "off"}`, { n: flag.allowlist }) : "";
  return (
    <Card data-testid="diag-gate" title={t("infra.diagGate.title")} description={t("infra.diagGate.subtitle")}
      actions={flag ? <Badge data-testid="diag-gate-flag" tone={flag.mode === "on" ? "success" : "neutral"}>{t("infra.diagGate.flagLine", { state: flagLabel })}</Badge> : undefined}>
      {error ? <OrgError error={error} onRetry={gate ? undefined : () => void load()} className="mb-3" /> : null}
      {!gate && !error ? <LoadingState label={t("lms.common.loading")} /> : null}
      {gate && gate.courses.length === 0 ? <p className="text-sm text-slate-600">{t("infra.diagGate.noCourses")}</p> : null}
      {gate && gate.courses.length > 0 ? (
        <ul className="grid gap-4 lg:grid-cols-2">
          {gate.courses.map((c) => (
            <CourseRow key={c.course_id} course={c} lang={lang as Lang} busy={busy === c.course_id} onToggle={(ok) => void toggle(c, ok)} />
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

function CourseRow({ course, lang, busy, onToggle }: { course: GateCourse; lang: Lang; busy: boolean; onToggle: (ok: boolean) => void }) {
  const { t } = useTranslation();
  const title = pickLocalized(course.title, lang, course.language as Lang);
  const owner = course.checks.find((c) => c.key === "owner_phone");
  const links = contentLinksLine(course.content_links, t, true); // audit 2026-12 §1: a warning row, not a check
  return (
    <li data-testid={`diag-gate-${course.course_id}`} data-ready={course.ready ? "1" : "0"}
      className="min-w-0 rounded-xl border border-slate-200 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="min-w-0 break-words text-base font-semibold leading-6 text-slate-900">{title}</h3>
        <Badge tone={course.ready ? "success" : "warning"}>{t(course.ready ? "infra.diagGate.ready" : "infra.diagGate.notReady")}</Badge>
      </div>
      <ul className="mt-2 divide-y divide-slate-100">
        {course.checks.map((check) => (
          <li key={check.key} data-testid={`diag-check-${check.key}`} data-ok={check.ok ? "1" : "0"} className="flex gap-2 py-2">
            {check.ok
              ? <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-success-700" />
              : <XCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-danger-700" />}
            <span className="min-w-0 text-sm leading-5">
              <span className="font-medium text-slate-900">{t(`infra.diagGate.check.${check.key}`)}</span>
              <span className="sr-only">{": "}{t(check.ok ? "infra.diagGate.ok" : "infra.diagGate.notOk")}</span>
              <span className="block break-words text-slate-600">{detail(check, course, lang, t)}</span>
            </span>
          </li>
        ))}
        {links ? (
          <li data-testid="diag-content-links" className="flex gap-2 py-2">
            <AlertTriangle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning-700" />
            <span className="min-w-0 text-sm leading-5">
              <span className="font-medium text-slate-900">{t("modules.contentLinks.label")}</span>
              <span className="block break-words text-slate-600">{links}</span>
            </span>
          </li>
        ) : null}
      </ul>
      {owner ? (
        <Checkbox data-testid="diag-owner-ok" checked={owner.ok} disabled={busy} onChange={(e) => onToggle(e.currentTarget.checked)}
          label={t("infra.diagGate.ownerToggle")} />
      ) : null}
      <div className="mt-1 border-t border-slate-100 pt-2 text-sm leading-5 text-slate-600" data-testid="diag-funnel">
        <p className="flex items-center gap-1.5 font-medium text-slate-800">
          <ClipboardCheck aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />
          {course.form === null ? t("infra.diagGate.noForm") : t("infra.diagGate.funnel", { form: course.form, offered: course.funnel.offered, skipped: course.funnel.skipped })}
        </p>
        {course.blocks.length > 0 ? (
          <ul className="mt-1 space-y-0.5">
            {course.blocks.map((b) => (
              <li key={b.assessment_id} className="break-words">
                {t("infra.diagGate.block", { part: t(`sections.${b.part}`), started: b.started, finished: b.finished, abandoned: b.abandoned })}
                {b.median_minutes !== null ? t("infra.diagGate.median", { min: b.median_minutes }) : ""}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </li>
  );
}

type T = (key: string, vars?: Record<string, string | number>) => string;

function detail(check: GateCheck, course: GateCourse, lang: Lang, t: T): string {
  const n = (k: string) => check.counts[k] ?? 0;
  switch (check.key) {
    case "coverage":
      return t("infra.diagGate.detail.coverage", {
        topics: n("topics_without_primary_module"), modules: n("modules_without_primary_topic"),
        neutral: n("neutral_modules_with_primary"), parts: n("parts_missing"), under: n("topics_under_covered"),
        untagged: n("items_without_topic"),
      });
    case "no_leak": {
      const titles = (course.leaked_assessments ?? []).map((a) => pickLocalized(a.title, lang, course.language as Lang)).join(", ");
      return t("infra.diagGate.detail.noLeak", { n: n("leaked_items") })
        + (titles ? t("infra.diagGate.detail.noLeakWhere", { titles }) : "");
    }
    case "videos":
      return t("infra.diagGate.detail.videos", { without: n("without_video"), lessons: n("lessons") });
    case "mock":
      return t("infra.diagGate.detail.mock", { n: n("published") });
    case "owner_phone":
      return course.owner_phone_ok_on
        ? t("infra.diagGate.detail.ownerDone", { date: formatDateIntl(new Date(course.owner_phone_ok_on), lang, { day: "numeric", month: "short", year: "numeric" }) })
        : t("infra.diagGate.detail.ownerTodo");
    default:
      return "";
  }
}
