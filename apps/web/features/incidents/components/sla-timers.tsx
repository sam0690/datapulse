"use client";

import type { Incident } from "@/lib/api/types";
import { SLA_MIN, formatDuration } from "@/lib/incidents";
import { useNow } from "@/lib/hooks";
import { cn } from "@/lib/utils";

/* PRD Appendix A targets as timers. Display only in v1: no breach alerts. */
export function SlaTimers({ inc }: { inc: Incident }) {
  const now = useNow();
  const t = SLA_MIN[inc.severity];
  if (!t) return <p className="text-sm text-muted">Sev 4: best effort, no response target.</p>;

  const detected = new Date(inc.detected_at).getTime();
  const line = (label: string, targetMin: number, doneAt: string | null) => {
    const due = detected + targetMin * 60_000;
    if (doneAt) {
      const took = (new Date(doneAt).getTime() - detected) / 1000;
      const ok = new Date(doneAt).getTime() <= due;
      return { label, text: `${label} in ${formatDuration(took)}`, tone: ok ? "text-ok" : "text-sev2" };
    }
    const left = (due - now) / 1000;
    return left >= 0
      ? { label, text: `${label} within ${formatDuration(left)}`, tone: left < 600 ? "text-sev2" : "text-ink" }
      : { label, text: `${label} overdue by ${formatDuration(left)}`, tone: "text-sev1" };
  };

  const rows = [line("Acknowledged", t.ack, inc.acknowledged_at)];
  if (inc.status !== "closed" || inc.resolved_at) rows.push(line("Resolved", t.resolve, inc.resolved_at));
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-1 text-sm font-medium" aria-label="Response targets">
      {rows.map((r) => (
        <li key={r.label} className={cn(r.tone)}>
          {r.text}
        </li>
      ))}
    </ul>
  );
}
