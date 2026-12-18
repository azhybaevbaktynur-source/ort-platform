"use client";

// Redesign S4: the grid model of one course, shared by «Уроки» (`ExamPath`) and the lesson page's course menu.
import { useMemo } from "react";
import type { PlanMark } from "@/lib/lms/examSpace";
import type { ItemRefOut, ModuleStudentOut } from "@/lib/lms/modulesTypes";
import { useProfile } from "@/lib/lms/profile";
import {
  courseStats, moduleGrid, moduleRefs, nextSquare, partGroups, startHereId, studioOrder,
  type CourseStats, type GridSquare, type ModuleGrid, type ModuleRef, type PartGroup,
} from "./grid";
import type { CourseMenuData } from "./CourseMenu";

type PlannedModule = ModuleStudentOut & { plan?: { mark: PlanMark; reason: Record<string, unknown> } };

export interface GridModel {
  grids: ModuleGrid[];
  parts: PartGroup<ModuleGrid>[];
  /** each module's subject and number inside it, as the student sees the grouped list */
  refs: Map<string, ModuleRef>;
  stats: CourseStats;
  next: GridSquare | null;
  /** the study plan's one «Начните здесь» module (UI_CONTRACT §2.2) */
  startId: string | null;
  hasPlan: boolean;
  menu: CourseMenuData;
}

export function markOfModule(mod: ModuleStudentOut): PlanMark | null {
  return (mod as PlannedModule).plan?.mark ?? null;
}

export function useGridModel(modules: ModuleStudentOut[], next: ItemRefOut | null | undefined, upNext: ItemRefOut | null | undefined,
  planned?: ModuleStudentOut[]): GridModel {
  const neutral = useProfile()?.neutral_subject ?? null;
  return useMemo(() => {
    const grids = studioOrder(modules).map(moduleGrid);
    const parts = partGroups(grids, (g) => g.mod.subject, neutral);
    const refs = moduleRefs(parts, (g) => g.mod.id);
    const stats = courseStats(grids);
    const nextSq = nextSquare(grids, next, upNext);
    // the plan marks: on «Уроки» the modules carry them; the lesson page passes the cached «Уроки» modules
    const marks = new Map((planned ?? modules).map((m) => [m.id, markOfModule(m)]));
    const hasPlan = [...marks.values()].some((x) => x !== null);
    const startId = hasPlan ? startHereId(grids, (m) => marks.get(m.id) ?? null) : null;
    const current = nextSq?.mod.id ?? grids.find((g) => !g.finished && g.total > 0)?.mod.id ?? null;
    const startRef = (startId && refs.get(startId)) || { subject: null, n: 0 };
    return {
      grids, parts, refs, stats, next: nextSq, startId, hasPlan,
      menu: { parts, modulesTotal: grids.length, lessonsTotal: stats.lessonsTotal, currentModuleId: current,
        planStart: hasPlan ? startRef : null },
    };
  }, [modules, next, upNext, planned, neutral]);
}
