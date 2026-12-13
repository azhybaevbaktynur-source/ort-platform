"use client";

// F7c: the cover of a course: cards (16:9), the overview banner and the settings preview. The teacher's picture (`cover_url`, already 1280 x 720 WebP) or a generated
// default: a soft gradient of the brand tints, a pale shape and one quiet mark (S9, STUDENT_IA_DESIGN §0.4: the subject or exam family mark of `courseMark`;
// never the brand's graduation cap), the tint picked from the course id, so a course looks the same everywhere. Never a dark or saturated colour (STUDENT_UI_FIX_PLAN 4.1, 7.1).
import React from "react";
import { CourseMark } from "@/lib/lms/courseIcon";
import { SubjectBadge, toneOfCourseSubject } from "@/components/lms/SubjectBadge";
import { cn } from "@/components/ui";

const TINTS = [
  "from-brand-100 to-brand-50",
  "from-brand-200/70 to-brand-50",
  "from-brand-50 to-brand-100",
  "from-brand-100 via-brand-50 to-brand-100",
];

function hash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

export function CourseCardCover({ courseId, coverUrl, examFamily, subject, card = false, thumb = false, className }: {
  courseId: string;
  coverUrl?: string | null;
  /** S9: the default cover's mark (`courseMark`); absent: the book */
  examFamily?: string | null;
  subject?: string | null;
  /** the course card: a fixed 150 px strip instead of 16:9 (banner and settings keep 16:9) */
  card?: boolean;
  /** mobile fix (MOBILE_REVIEW §3.2): on phones the course card's cover is a 64 px square tile left of the text, the
   * mark centred and the decoration left out; from 640 px it is the card's 150 px strip */
  thumb?: boolean;
  className?: string;
}) {
  const h = hash(courseId);
  const tone = toneOfCourseSubject(subject);
  return (
    <div className={cn("relative w-full overflow-hidden bg-brand-50", card ? "h-[150px]" : "aspect-video",
      thumb && "max-sm:h-16 max-sm:w-16 max-sm:shrink-0 max-sm:rounded-xl", className)}>
      {coverUrl
        // eslint-disable-next-line @next/next/no-img-element
        ? <img src={coverUrl} alt="" loading="lazy" decoding="async" draggable={false} className="h-full w-full object-cover" />
        : (
          <div aria-hidden="true" className={cn("absolute inset-0 bg-gradient-to-br", TINTS[(h >>> 3) % TINTS.length])}>
            <span className={cn("absolute -right-8 -top-10 h-36 w-36 rounded-full bg-navy-800/10", thumb && "max-sm:hidden")} />
            <span className={cn("absolute -bottom-12 left-6 h-28 w-28 rounded-full bg-white/50", thumb && "max-sm:hidden")} />
            {/* slice 2: a subject course shows its mark in its subject colour's circle (`SubjectBadge`); others keep
                the quiet mark */}
            {tone
              ? (
                <SubjectBadge tone={tone} size="xl" className={cn("absolute bottom-3 right-4", thumb && "max-sm:inset-0 max-sm:m-auto max-sm:h-8 max-sm:w-8")}>
                  <CourseMark course={{ exam_family: examFamily, subject }} strokeWidth={2} />
                </SubjectBadge>
              )
              : <CourseMark course={{ exam_family: examFamily, subject }} strokeWidth={1.5}
                className={cn("absolute bottom-3 right-4 h-12 w-12 text-brand-700/60", thumb && "max-sm:inset-0 max-sm:m-auto max-sm:h-8 max-sm:w-8 max-sm:text-brand-700/80")} />}
          </div>
        )}
    </div>
  );
}
