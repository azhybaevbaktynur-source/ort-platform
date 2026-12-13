"use client";

// Student redesign slice 5 (docs/designs/student-khan-layout.md §8.5, gap «Помощь, О нас, Контакты»): the home's small
// footer. Помощь · О нас · Контакты · Документы (the privacy page's documents list; the test student, who has no account
// page of their own, reads the policy itself). No «Стать преподавателем»: a student never gets a teacher link
// (teacher-signup.spec «no teacher link anywhere for a student"); teaching starts from the public site.
import React from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { cn, focusRing } from "@/components/ui";

export function StudentFooter({ testStudent }: { testStudent: boolean }) {
  const { lang, t } = useTranslation();
  const links: [string, string][] = [
    [`/${lang}/help`, t("student.top.account.help")],
    [`/${lang}/about`, t("student.top.account.about")],
    [`/${lang}/contacts`, t("student.top.account.contacts")],
    [testStudent ? `/${lang}/policies/privacy` : `/${lang}/privacy`, t("home.hub.footer.documents")],
  ];
  return (
    <footer className="border-t border-slate-200 pt-4 max-sm:pt-3">
      <nav aria-label={t("home.hub.footer.label")}>
        <ul className="flex flex-wrap gap-x-5 gap-y-0 max-sm:grid max-sm:grid-cols-2 max-sm:gap-x-4">
          {links.map(([href, label]) => (
            <li key={href}>
              <Link href={href}
                className={cn("inline-flex min-h-11 items-center rounded text-[13px] font-medium text-slate-600 hover:text-brand-700 hover:underline max-sm:text-[12px] sm:min-h-0 sm:py-1", focusRing)}>
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </footer>
  );
}
