import type { Handover } from "@/lib/api/types";

/* Shifts are defined in their template's timezone; show them there so "Evening 18:00" always reads 18:00. */
export const dayKey = (iso: string, tz: string) => new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(new Date(iso));

export const hm = (iso: string, tz: string) =>
  new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));

export const dayLabel = (key: string) =>
  new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(key + "T00:00:00Z"));

export const addDays = (key: string, n: number) => {
  const d = new Date(key + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};

/* Monday of the week containing `key` (YYYY-MM-DD). */
export const weekStart = (key: string) => {
  const dow = (new Date(key + "T00:00:00Z").getUTCDay() + 6) % 7;
  return addDays(key, -dow);
};

export const HANDOVER_STATUS: Record<Handover["status"], string> = {
  draft: "Draft",
  submitted: "Submitted",
  clarification_requested: "Clarification requested",
  acknowledged: "Acknowledged",
};

export const HANDOVER_TONE: Record<Handover["status"], string> = {
  draft: "border-line text-muted",
  submitted: "border-action text-action",
  clarification_requested: "border-sev2 text-sev2",
  acknowledged: "border-ok text-ok",
};
