"use client";

// Admin review 2026-12 #14: the platform admin's announcements at the top of the student home. Each one can be closed;
// closed ids are remembered in this browser only (localStorage, wrapped: a private window or blocked storage just shows
// the banner again). The server sends nothing to people who teach.
import React, { useEffect, useState } from "react";
import { Info, TriangleAlert, X } from "lucide-react";
import { useTranslation } from "@/lib/i18n/context";
import { listMyPlatformAnnouncements, type ActiveAnnouncementOut } from "@/lib/lms/platformAnnouncements";
import { IconButton, cn } from "@/components/ui";

const STORE_KEY = "platform_announcements_dismissed";
const STORE_MAX = 50;

function readDismissed(): string[] {
  try {
    const raw = window.localStorage.getItem(STORE_KEY);
    const ids = raw ? JSON.parse(raw) : [];
    return Array.isArray(ids) ? ids.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function writeDismissed(ids: string[]): void {
  try {
    window.localStorage.setItem(STORE_KEY, JSON.stringify(ids.slice(-STORE_MAX)));
  } catch {
    // storage blocked or full: the banner only stays closed until the page reloads
  }
}

const LOOK = {
  info: { box: "border-brand-200 bg-brand-50 text-brand-900", Icon: Info },
  warning: { box: "border-warning-300 bg-warning-50 text-warning-900", Icon: TriangleAlert },
} as const;

export function PlatformAnnouncementBanner() {
  const { lang, t } = useTranslation();
  const [items, setItems] = useState<ActiveAnnouncementOut[]>([]);
  const [dismissed, setDismissed] = useState<string[]>([]);

  useEffect(() => {
    let alive = true;
    setDismissed(readDismissed());
    listMyPlatformAnnouncements(lang)
      .then((rows) => { if (alive) setItems(rows); })
      .catch(() => { /* a banner is never worth an error on the home page */ });
    return () => { alive = false; };
  }, [lang]);

  const visible = items.filter((a) => !dismissed.includes(a.id));
  if (visible.length === 0) return null;
  const close = (id: string) => {
    const next = [...readDismissed().filter((x) => x !== id), id];
    writeDismissed(next);
    setDismissed(next);
  };
  return (
    <div className="space-y-3">
      {visible.map((a) => {
        const { box, Icon } = LOOK[a.level] ?? LOOK.info;
        return (
          <section key={a.id} role="status" aria-label={t("platformAnnouncements.banner.label")}
            className={cn("flex items-start gap-x-3 rounded-2xl border py-3 pl-4 pr-1.5 text-sm leading-6", box)}>
            <Icon aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0" />
            <p className="min-w-0 flex-1 whitespace-pre-line break-words font-medium">{a.text}</p>
            <IconButton aria-label={t("platformAnnouncements.banner.dismiss")} icon={<X />} onClick={() => close(a.id)}
              className="-my-2 text-current hover:bg-black/5 hover:text-current" />
          </section>
        );
      })}
    </div>
  );
}
