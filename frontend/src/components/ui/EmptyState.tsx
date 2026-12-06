import React from "react";
import { Inbox } from "lucide-react";
import { Mascot, type MascotPose } from "./Mascot";
import { cn } from "./utils";

export interface EmptyStateProps {
  /** What this place is for ("No courses yet."). */
  title: React.ReactNode;
  /** The next step ("Join a course with a code from your teacher."). */
  description?: React.ReactNode;
  /** One button or link that takes the next step. */
  action?: React.ReactNode;
  icon?: React.ReactNode;
  /** Shown instead of the icon. Small, so the action stays on the first screen of a phone. */
  mascot?: MascotPose;
  /** `plain` drops the dashed border (inside a Card or Table). */
  variant?: "bordered" | "plain";
  className?: string;
}

export function EmptyState({ title, description, action, icon, mascot, variant = "bordered", className }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center px-4 py-8 text-center sm:py-10", variant === "bordered" && "rounded-2xl border border-dashed border-slate-300 bg-white", className)}>
      {mascot
        ? <Mascot pose={mascot} size={96} className="mb-3 h-16 w-auto sm:h-24" />
        : (
          <span aria-hidden="true" className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-600 [&>svg]:h-5 [&>svg]:w-5 sm:h-12 sm:w-12 sm:[&>svg]:h-6 sm:[&>svg]:w-6">
            {icon ?? <Inbox />}
          </span>
        )}
      <p className="max-w-md break-words text-base font-semibold leading-6 text-slate-900 hyphens-auto">{title}</p>
      {description && <p className="mt-1 max-w-md text-sm leading-6 text-slate-600">{description}</p>}
      {action && <div className="mt-4 flex flex-col items-stretch gap-2 sm:flex-row sm:items-center">{action}</div>}
    </div>
  );
}
