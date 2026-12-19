"use client";

import React from "react";
import { LmsShell } from "@/components/lms/LmsShell";
import { TeacherTemplatesGate } from "@/components/lms/examTemplates/TeacherTemplatesGate";
import { TeachingShell } from "@/components/lms/teaching/TeachingShell"; // staff redesign R5: the teaching side menu

export default function ExamTemplatesLayout({ children }: { children: React.ReactNode }) {
  return (
    <LmsShell>
      <TeacherTemplatesGate>
        <TeachingShell>{children}</TeachingShell>
      </TeacherTemplatesGate>
    </LmsShell>
  );
}
