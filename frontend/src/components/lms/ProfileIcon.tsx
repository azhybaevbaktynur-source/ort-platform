"use client";

// G1 (COURSE_GENERALITY_AUDIT §7.5): the one name -> icon map of the exam profiles' parts and subjects. Keyed by the
// profile's icon names, never by a part or subject key; an unknown name (or none) draws the neutral light bulb.
import React from "react";
import { BookOpen, Calculator, Lightbulb, Link2, PenLine } from "lucide-react";
import { cn } from "@/components/ui";

type IconComponent = React.ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" }>;

const ICONS: Record<string, IconComponent> = {
  calculator: Calculator,
  link: Link2,
  book: BookOpen,
  pencil: PenLine,
  lightbulb: Lightbulb,
};

export function ProfileIcon({ name, className = "h-4 w-4" }: { name: string | null | undefined; className?: string }) {
  const Icon = (name && ICONS[name]) || Lightbulb;
  return <Icon aria-hidden="true" className={cn("shrink-0", className)} />;
}
