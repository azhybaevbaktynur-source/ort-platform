"use client";

/**
 * Step 3a S9 (STUDENT_IA_DESIGN §0.4, V11–V12): a course's mark, one place for the whole student UI. `courseMark`
 * picks the icon from `exam_family` / `subject` (the key logic is `courseMarkKey.ts`, checked by
 * `courseIcon.check.ts`); `CourseMark` draws it with a `data-icon` attribute (size and colour from the caller: this
 * folder is not in Tailwind's `content`, so no class names live here). The sidebar / «Ещё» row's thumbnail-or-mark is
 * `components/lms/student/CourseRowMark.tsx`.
 * Brand rework Phase 1 (owner 2026-12-18): Phosphor duotone glyphs (MIT) instead of lucide; the keys stay the same.
 */
import React from "react";
import type { Icon } from "@phosphor-icons/react";
import { AtomIcon } from "@phosphor-icons/react/dist/csr/Atom";
import { BankIcon } from "@phosphor-icons/react/dist/csr/Bank";
import { BookOpenTextIcon } from "@phosphor-icons/react/dist/csr/BookOpenText";
import { CertificateIcon } from "@phosphor-icons/react/dist/csr/Certificate";
import { ChalkboardTeacherIcon } from "@phosphor-icons/react/dist/csr/ChalkboardTeacher";
import { DnaIcon } from "@phosphor-icons/react/dist/csr/Dna";
import { ExamIcon } from "@phosphor-icons/react/dist/csr/Exam";
import { FlaskIcon } from "@phosphor-icons/react/dist/csr/Flask";
import { GlobeHemisphereWestIcon } from "@phosphor-icons/react/dist/csr/GlobeHemisphereWest";
import { SigmaIcon } from "@phosphor-icons/react/dist/csr/Sigma";
import { TranslateIcon } from "@phosphor-icons/react/dist/csr/Translate";
import { courseMarkKey, type CourseMarkInput, type CourseMarkKey } from "./courseMarkKey";

const ICONS: Record<CourseMarkKey, Icon> = {
  sigma: SigmaIcon,
  atom: AtomIcon,
  "flask-conical": FlaskIcon,
  dna: DnaIcon,
  landmark: BankIcon,
  globe: GlobeHemisphereWestIcon,
  languages: TranslateIcon,
  "book-text": BookOpenTextIcon,
  award: ExamIcon, // ORT main course
  "clipboard-check": CertificateIcon, // НЦТ main course
  "book-open": ChalkboardTeacherIcon, // a teacher's course
};

/** The course's mark: its key (for `data-icon`) and its icon. */
export function courseMark(c: CourseMarkInput | null | undefined): { key: CourseMarkKey; Icon: Icon } {
  const key = courseMarkKey(c);
  return { key, Icon: ICONS[key] };
}

/** The mark as an element; size and colour come from the caller (`className`). `strokeWidth` is accepted for the
 * lucide-era callers and ignored (Phosphor draws by weight). */
export function CourseMark({ course, className }: {
  course: CourseMarkInput | null | undefined;
  className?: string;
  strokeWidth?: number;
}) {
  const { key, Icon } = courseMark(course);
  // 24 px like the lucide default; a size class on `className` wins over the attributes
  return <Icon aria-hidden="true" data-icon={key} className={className} size={24} weight="duotone" />;
}
