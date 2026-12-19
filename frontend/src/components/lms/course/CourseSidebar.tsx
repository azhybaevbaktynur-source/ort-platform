"use client";

// Phase 8c S1 (PHASE_8C_DESIGN §2.1-§2.3): the short left course sidebar for staff and read-only viewers (step 3a:
// students have the course space, `CourseFrame`), a "Course menu" sheet on phones.
// Links and active state come from `courseNavItems` (lib/lms/nav.ts); readers do not get Announcements and Files
// until something is published there.
// FB8-5 S1 (STAFF_UX_AUDIT §2, D-FB8-5-1/2): staff get the five sections and a labelled "More" group.
// Staff redesign R5 (staff-ui-redesign.md §5-§6, preview v2): one course menu on every teacher course page (attempt
// results included); links without icons; the course is named once, at the top of the menu (S6): «Мои курсы» back
// link, the course mark and title, the status chip and «Режим ученика». Phones: the title line above the section
// button, the rest at the top of the bottom sheet.
import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CaretLeftIcon } from "@phosphor-icons/react/dist/csr/CaretLeft";
import { useTranslation } from "@/lib/i18n/context";
import { CourseMark } from "@/lib/lms/courseIcon";
import { pickLocalized } from "@/lib/lms/localized";
import { courseNavItems, courseNavRole } from "@/lib/lms/nav";
import { isStaffCourse, type CourseOut } from "@/lib/lms/types";
import { isLockedOrt } from "@/lib/lms/templates";
import { AreaShell } from "@/components/ui/AreaShell";
import { cn, focusRing } from "@/components/ui";
import { CourseStatusBadge, TemplateLockBadge } from "./StaffCourseUi";
import { StudentViewButton } from "./StudentViewBanner";

/** The course named once: mark, title (a link to the course page), status; `compact` for the phone line. */
function CourseIdentity({ course, compact = false }: { course: CourseOut; compact?: boolean }) {
  const { lang, t } = useTranslation();
  const pathname = usePathname() || "";
  const href = `/${lang}/courses/${course.id}`;
  const title = pickLocalized(course.title, lang, course.default_language) || t("courses.list.untitled");
  return (
    <div className="flex min-w-0 items-center gap-2.5" data-testid={compact ? "course-identity-phone" : "course-identity"}>
      <span aria-hidden="true"
        className={cn("grid shrink-0 place-items-center rounded-[10px] border border-slate-200 bg-white text-brand-700", compact ? "h-9 w-9" : "h-10 w-10")}>
        <CourseMark course={course} className={compact ? "h-5 w-5" : "h-6 w-6"} />
      </span>
      <div className="min-w-0">
        <Link href={href} aria-current={pathname === href ? "page" : undefined}
          className={cn("block break-words rounded font-semibold leading-5 text-slate-900 hover:text-brand-700", compact ? "text-sm" : "text-[15px]", focusRing)}>
          {title}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <CourseStatusBadge status={course.status} />
          <TemplateLockBadge course={course} />
        </div>
      </div>
    </div>
  );
}

export function CourseSidebar({ course, children }: { course: CourseOut; children: React.ReactNode }) {
  const { lang, t } = useTranslation();
  const pathname = usePathname() || "";
  const role = courseNavRole(course);
  // Phase 9 UX: same predicate as the course layout's Teaching area (org admins get the staff serializer)
  const links = courseNavItems(course, role, pathname, t, { staffShape: isStaffCourse(course), examCourse: isLockedOrt(course) });
  // Phase 8c S1 (§6): «Режим ученика» for the course's teacher and assistant (never a read-only viewer)
  const staffMember = (course.my_enrollment.role === "teacher" || course.my_enrollment.role === "assistant") && !course.my_enrollment.read_only;
  const heading = (
    <div className="space-y-3">
      <Link href={`/${lang}/courses`}
        className={cn("inline-flex min-h-11 items-center gap-1 rounded text-sm font-medium text-brand-700 hover:underline md:min-h-0", focusRing)}>
        <CaretLeftIcon aria-hidden="true" className="h-3.5 w-3.5" />{t("courses.list.title")}
      </Link>
      <CourseIdentity course={course} />
      {staffMember && <StudentViewButton courseId={course.id} />}
    </div>
  );
  return (
    <AreaShell
      label={t("courses.home.tabsLabel")}
      menuLabel={t("courseNav.menu")}
      heading={heading}
      phoneHeading={<CourseIdentity course={course} compact />}
      items={links.map((l) => ({
        href: l.href, label: l.label, active: l.active,
        group: l.group === "more" ? t("courseNav.more") : undefined,
      }))}
    >
      {children}
    </AreaShell>
  );
}
