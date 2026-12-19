"use client";

import React, { useEffect, useId, useState } from "react";
import Link from "next/link";
import { CaretDownIcon } from "@phosphor-icons/react/dist/csr/CaretDown";
import { ListIcon } from "@phosphor-icons/react/dist/csr/List";
import { Sheet } from "./Sheet";
import { cn, focusRing } from "./utils";
import { LoadingState } from "./Skeleton";
import { useStaffDictionary, useTranslation } from "@/lib/i18n/context"; // performance audit S4

/*
 * Area frame (Phase 6b S5b, 2026-10-25_PHASE_6_DESIGN.md §3 and §8.3): the sections of one staff area (Teaching, a
 * course, Organization, Platform admin) as a side menu from `md`.
 *
 * Staff redesign R5 (staff-ui-redesign.md §5, preview v2; owner 2026-12-20 answer 5): one frame for every staff area.
 * White canvas, a hairline right of the side menu, sentence-case group labels, links without icons. On phones one
 * section button ("Menu · Active link") opens the menu as a bottom sheet (`Sheet`: focus trap, Esc, backdrop) in every
 * area; the organization's scrolling tab row is gone. Choosing a link closes the sheet.
 */

export interface AreaNavItem {
  href: string;
  label: string;
  active: boolean;
  /** Small count after the label (for example waiting requests). */
  count?: number | null;
  /**
   * FB8 S0 (STAFF_UX_AUDIT §1): the group label this item sits under ("Content", "Access"). Consecutive items with the
   * same group form one labelled section of the side menu (and of the phone sheet); items without one form an
   * unlabelled section. When no item has a group the menu is one flat list.
   */
  group?: string;
  /** PERFORMANCE_AUDIT S3: asks the target page's cheap reads on hover or focus, before the click. */
  prefetch?: () => void;
}

export interface AreaShellProps {
  /** Accessible name of the section navigation. */
  label: string;
  items: AreaNavItem[];
  /** Top of the side menu (area or organization name, the course identity). Phones show it at the top of the sheet. */
  heading?: React.ReactNode;
  /** Phones: a compact line above the section button (the course name), where `heading` is only in the sheet. */
  phoneHeading?: React.ReactNode;
  /** Content above both menu and page, full width (for example a suspended-organization banner). */
  banner?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  /** The section button's text before the active link ("Course menu"); default `label`. */
  menuLabel?: string;
  /** A short line under the side menu (and at the end of the sheet). */
  navFooter?: React.ReactNode;
}

/** Splits the items into runs of the same `group` (in order); one unlabelled run when no item has a group. */
function groupRuns(items: AreaNavItem[]): { label?: string; items: AreaNavItem[] }[] {
  const runs: { label?: string; items: AreaNavItem[] }[] = [];
  for (const it of items) {
    const last = runs[runs.length - 1];
    if (last && last.label === it.group) last.items.push(it);
    else runs.push({ label: it.group, items: [it] });
  }
  return runs;
}

function NavList({ items, onChoose }: { items: AreaNavItem[]; onChoose?: () => void }) {
  const baseId = useId();
  if (!items.some((i) => i.group)) return <NavLinks items={items} onChoose={onChoose} />;
  return (
    <div>
      {groupRuns(items).map((run, idx) => {
        const headingId = `${baseId}-g${idx}`;
        return (
          <div key={`${idx}-${run.label ?? ""}`} className={idx === 0 ? undefined : run.label ? "mt-4" : "mt-0.5"}>
            {/* R5 (S3): sentence case, no letter-spacing */}
            {run.label && <p id={headingId} className="mb-1 px-3 text-xs font-medium leading-4 text-slate-500">{run.label}</p>}
            <NavLinks items={run.items} onChoose={onChoose} labelledBy={run.label ? headingId : undefined} />
          </div>
        );
      })}
    </div>
  );
}

function NavLinks({ items, onChoose, labelledBy }: { items: AreaNavItem[]; onChoose?: () => void; labelledBy?: string }) {
  return (
    <ul className="space-y-0.5" aria-labelledby={labelledBy}>
      {items.map((i) => (
        <li key={i.href}>
          <Link href={i.href} aria-current={i.active ? "page" : undefined} onClick={onChoose}
            onPointerEnter={i.prefetch} onFocus={i.prefetch}
            className={cn(
              "flex min-h-11 items-center gap-2 rounded-lg px-3 py-2 text-ui font-medium transition-colors md:min-h-9 md:py-1.5",
              focusRing,
              i.active ? "bg-brand-50 text-brand-800" : "text-slate-700 hover:bg-slate-100 hover:text-slate-900",
            )}>
            <span className="min-w-0 flex-1 break-words">{i.label}</span>
            {i.count ? <span className="shrink-0 text-xs font-semibold tabular-nums text-brand-700">{i.count}</span> : null}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function PhoneSheet({ label, menuLabel, items, heading, phoneHeading, navFooter }: {
  label: string; menuLabel: string; items: AreaNavItem[]; heading?: React.ReactNode; phoneHeading?: React.ReactNode;
  navFooter?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const sheetId = useId();
  const active = items.find((i) => i.active);
  const activeHref = active?.href;
  // a navigation (link chosen, back button) closes the sheet
  useEffect(() => { setOpen(false); }, [activeHref]);
  return (
    <div className="mb-4 md:hidden">
      {phoneHeading && <div className="mb-3">{phoneHeading}</div>}
      <button type="button" aria-expanded={open} aria-haspopup="dialog" aria-controls={open ? sheetId : undefined}
        onClick={() => setOpen(true)}
        // MOBILE_REVIEW §3.4: one 44 px line (a long area · page label is cut, the sheet shows it whole)
        className={cn("flex h-11 w-full items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 text-left text-ui font-medium text-slate-800 hover:bg-slate-50", focusRing)}>
        <ListIcon aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />
        <span className="min-w-0 flex-1 truncate">
          {menuLabel}{active ? <> · <span className="font-semibold text-slate-900">{active.label}</span></> : null}
        </span>
        <CaretDownIcon aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-500" />
      </button>
      <Sheet open={open} onClose={() => setOpen(false)} title={menuLabel} id={sheetId}>
        {heading && <div className="mb-3 border-b border-slate-200 px-3 pb-3">{heading}</div>}
        <nav aria-label={label}>
          <NavList items={items} onChoose={() => setOpen(false)} />
          {navFooter && <div className="mt-4 px-3 text-xs leading-5 text-slate-600">{navFooter}</div>}
        </nav>
      </Sheet>
    </div>
  );
}

/**
 * The side menu frame of a staff area (teaching, course, organization, platform admin): a side menu from `md`, one
 * section button with a bottom sheet on phones. Give items a `group` to split a long menu into labelled sections.
 */
export function AreaShell({ label, items, heading, phoneHeading, banner, children, className, menuLabel, navFooter }: AreaShellProps) {
  // S4: staff strings live in their own dictionary part; neutral loading state until it is here (never raw keys).
  // Integration fix: meanwhile the area renders hidden under that state (as S1 under the neutral frame), so the page's
  // requests start at once; the wrapper stays in place, so nothing remounts when the strings arrive.
  const staffReady = useStaffDictionary();
  const { t } = useTranslation();
  return (
    <>
    {!staffReady && <LoadingState label={t("lms.common.loading")} />}
    <div className={staffReady ? "contents" : "hidden"}>
    <div className={className}>
      {banner}
      <PhoneSheet label={label} menuLabel={menuLabel ?? label} items={items} heading={heading} phoneHeading={phoneHeading}
        navFooter={navFooter} />
      <div className="md:flex md:items-stretch md:gap-6 lg:gap-8">
        {/* R5 (S1): no card; a hairline divides the menu from the page. The heading (the course or organization named
            once) sits above the navigation landmark, which holds only the section links */}
        <div data-testid="area-side-menu"
          className="hidden md:block md:w-52 md:shrink-0 md:border-r md:border-slate-200 md:pr-3 lg:w-[232px]">
          {heading && <div className="mb-3 border-b border-slate-200 px-3 pb-3">{heading}</div>}
          <nav aria-label={label}>
            <NavList items={items} />
            {navFooter && <p className="mt-4 px-3 text-xs leading-5 text-slate-600">{navFooter}</p>}
          </nav>
        </div>
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </div>
    </div>
    </>
  );
}
