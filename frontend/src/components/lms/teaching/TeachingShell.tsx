"use client";

// Staff redesign R5 (staff-ui-redesign.md §5, owner 2026-12-20 answer 2): the teaching area's side menu, the same frame
// as the organization and platform admin areas: Курсы · На проверке · Схемы оценивания · Шаблоны тестов. «На проверке»
// carries the count of hand-ins waiting in all the teacher's courses (`GET /me/to-grade`, cached a minute). Course pages
// have their own menu (`CourseSidebar`).
import React from "react";
import { usePathname } from "next/navigation";
import { useTranslation } from "@/lib/i18n/context";
import { useLmsMe } from "@/lib/lms/useLmsMe";
import { useCachedMe } from "@/lib/lms/meCache";
import { prefetchTeachingCourses } from "@/lib/lms/pageData";
import { getMyToGrade, type MyToGradeOut } from "@/lib/lms/todo";
import { useCached } from "@/lib/lms/swr";
import { AreaShell, type AreaNavItem } from "@/components/ui/AreaShell";

/** SWR key of the side menu count; the «На проверке» page refreshes it with what it loads. */
export const TO_GRADE_COUNT_KEY = "teaching:to-grade-count";

export function TeachingShell({ children }: { children: React.ReactNode }) {
  const { lang, t } = useTranslation();
  const pathname = usePathname() || "";
  const { me: fresh } = useLmsMe();
  const cached = useCachedMe();
  const me = fresh ?? cached;
  const teaches = !!me && (me.is_teacher || me.can_create_courses);
  const canCreate = !!me?.can_create_courses;
  const isAdmin = !!me?.is_platform_admin;
  // the count only for people who teach (a platform admin who teaches nothing has no hand-ins to grade)
  const { data } = useCached<MyToGradeOut>(teaches ? TO_GRADE_COUNT_KEY : null, () => getMyToGrade({ limit: 1 }), { ttl: 60_000 });
  const rest = pathname.replace(/^\/(en|ky|ru)(?=\/|$)/, "") || "/";
  const base = `/${lang}`;
  const items: AreaNavItem[] = [
    {
      href: `${base}/courses`, label: t("teachingNav.courses"), prefetch: prefetchTeachingCourses,
      active: rest === "/courses" || rest === "/courses/new" || rest === "/courses/trash",
    },
    ...(teaches ? [{ href: `${base}/courses/to-grade`, label: t("teachingNav.toGrade"), active: rest === "/courses/to-grade", count: data?.total ?? null }] : []),
    ...(canCreate || isAdmin ? [{ href: `${base}/grading-schemes`, label: t("lms.nav.gradingSchemes"), active: rest.startsWith("/grading-schemes") }] : []),
    { href: `${base}/exam-templates`, label: t("examTemplates.nav.title"), active: rest.startsWith("/exam-templates") },
  ];
  return (
    <AreaShell label={t("teachingNav.label")} menuLabel={t("shell.areas.teaching")} items={items}>
      {children}
    </AreaShell>
  );
}
