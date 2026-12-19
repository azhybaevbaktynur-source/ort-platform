"use client";

import React from "react";
import { LmsShell } from "@/components/lms/LmsShell";
import { TeachingShell } from "@/components/lms/teaching/TeachingShell"; // staff redesign R5: the teaching side menu

export default function GradingSchemesLayout({ children }: { children: React.ReactNode }) {
  return (
    <LmsShell>
      <TeachingShell>{children}</TeachingShell>
    </LmsShell>
  );
}
