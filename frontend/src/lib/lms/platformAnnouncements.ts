// Platform announcements (admin review 2026-12 #14): the admin page's routes and the student's banners.
import { lmsFetch } from "./client";
import type { PageOut } from "./types";

export type AnnouncementLevel = "info" | "warning";
export type AnnouncementStatus = "scheduled" | "active" | "ended" | "archived";
export type AnnouncementEmailState = "none" | "queued" | "sending" | "done" | "cancelled";

export interface PlatformAnnouncementOut {
  id: string;
  text_ru: string;
  text_ky: string | null;
  text_en: string | null;
  level: AnnouncementLevel;
  starts_at: string;
  ends_at: string | null;
  created_at: string;
  archived_at: string | null;
  status: AnnouncementStatus;
  send_email: boolean;
  email_state: AnnouncementEmailState;
  email_total: number;
  email_sent: number;
  email_failed: number;
}

export interface AnnouncementEstimateOut {
  recipients: number;
  daily_limit: number;
  days: number;
}

export interface AnnouncementIn {
  text_ru: string;
  text_ky: string | null;
  text_en: string | null;
  level: AnnouncementLevel;
  starts_at: string | null;
  ends_at: string | null;
}

/** One banner on the student home, already in the asked language (Russian when there is no translation). */
export interface ActiveAnnouncementOut {
  id: string;
  level: AnnouncementLevel;
  text: string;
  starts_at: string;
}

const B = "/platform/announcements";
const enc = encodeURIComponent;

export const listPlatformAnnouncements = (cursor: string | null) =>
  lmsFetch<PageOut<PlatformAnnouncementOut>>(B, { params: { cursor, limit: 25 } });
export const getAnnouncementEstimate = () => lmsFetch<AnnouncementEstimateOut>(`${B}/email-estimate`);
export const createPlatformAnnouncement = (body: AnnouncementIn & { send_email: boolean }) =>
  lmsFetch<PlatformAnnouncementOut>(B, { method: "POST", body });
export const updatePlatformAnnouncement = (id: string, body: AnnouncementIn) =>
  lmsFetch<PlatformAnnouncementOut>(`${B}/${enc(id)}`, { method: "PATCH", body });
export const archivePlatformAnnouncement = (id: string) =>
  lmsFetch<PlatformAnnouncementOut>(`${B}/${enc(id)}/archive`, { method: "POST", body: {} });
export const startAnnouncementEmail = (id: string) =>
  lmsFetch<PlatformAnnouncementOut>(`${B}/${enc(id)}/email`, { method: "POST", body: {} });
export const cancelAnnouncementEmail = (id: string) =>
  lmsFetch<PlatformAnnouncementOut>(`${B}/${enc(id)}/email/cancel`, { method: "POST", body: {} });

export const listMyPlatformAnnouncements = (lang: string) =>
  lmsFetch<ActiveAnnouncementOut[]>("/me/platform-announcements", { params: { lang } });
