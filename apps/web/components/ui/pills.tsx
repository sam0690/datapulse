import { SEVERITY_LABEL, STATUS_LABEL } from "@/lib/incidents";
import type { IncidentStatus, Severity } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const sevTone: Record<Severity, string> = {
  sev1: "border-sev1 bg-sev1 text-white",
  sev2: "border-sev2 text-sev2",
  sev3: "border-sev3 text-sev3",
  sev4: "border-line text-muted",
};

/* State only: colour here says how bad (severity) or how far along (status). */
export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={cn("inline-flex h-6 items-center rounded-sm border px-2 text-[13px] font-medium", sevTone[severity])}>
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

const statusTone: Record<IncidentStatus, string> = {
  open: "border-ink text-ink",
  investigating: "border-action text-action",
  mitigated: "border-sev3 text-sev3",
  resolved: "border-ok text-ok",
  closed: "border-line text-muted",
  reopened: "border-sev2 text-sev2",
};

export function StatusPill({ status }: { status: IncidentStatus }) {
  return (
    <span className={cn("inline-flex h-6 items-center rounded-full border px-3 text-[13px] font-medium", statusTone[status])}>
      {STATUS_LABEL[status]}
    </span>
  );
}
