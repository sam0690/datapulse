import type { IncidentStatus, Severity } from "@/lib/api/types";

export const STATUS_LABEL: Record<IncidentStatus, string> = {
  open: "Open",
  investigating: "Investigating",
  mitigated: "Mitigated",
  resolved: "Resolved",
  closed: "Closed",
  reopened: "Reopened",
};
export const STATUSES = Object.keys(STATUS_LABEL) as IncidentStatus[];
export const OPEN_STATES: IncidentStatus[] = ["open", "investigating", "mitigated", "reopened"];

export const SEVERITY_LABEL: Record<Severity, string> = {
  sev1: "Sev 1",
  sev2: "Sev 2",
  sev3: "Sev 3",
  sev4: "Sev 4",
};
export const SEVERITIES = Object.keys(SEVERITY_LABEL) as Severity[];

/* Button wording for each target status (verb + object). */
export const TRANSITION_LABEL: Record<IncidentStatus, string> = {
  open: "Move back to open",
  investigating: "Start investigating",
  mitigated: "Mark mitigated",
  resolved: "Resolve incident",
  closed: "Close incident",
  reopened: "Reopen incident",
};

export const FIX_TYPES = ["rerun", "code_fix", "config_change", "upstream_fix", "data_patch", "infra", "other"] as const;
export const FIX_LABEL: Record<(typeof FIX_TYPES)[number], string> = {
  rerun: "Rerun",
  code_fix: "Code fix",
  config_change: "Config change",
  upstream_fix: "Upstream fix",
  data_patch: "Data patch",
  infra: "Infrastructure",
  other: "Other",
};

/* PRD Appendix A response targets, minutes. Display only in v1 (no breach alerts). */
export const SLA_MIN: Record<Severity, { ack: number; resolve: number } | null> = {
  sev1: { ack: 15, resolve: 4 * 60 },
  sev2: { ack: 30, resolve: 8 * 60 },
  sev3: { ack: 120, resolve: 2 * 24 * 60 },
  sev4: null,
};

export function formatDuration(totalSeconds: number): string {
  const s = Math.abs(Math.round(totalSeconds));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  if (m) return `${m} min`;
  return `${s} s`;
}

export function formatTime(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  }).format(new Date(iso));
}

/* <input type="datetime-local"> value for "now minus n minutes", in the browser's zone. */
export function localInputValue(date = new Date()): string {
  const d = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return d.toISOString().slice(0, 16);
}
