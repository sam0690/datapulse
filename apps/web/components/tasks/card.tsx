"use client";

import { GripVertical } from "lucide-react";
import Link from "next/link";

import type { TaskCard } from "@/lib/api/types";
import { PRIORITY_LABEL, PRIORITY_TONE, TYPE_LABEL, formatDue, initials } from "@/lib/tasks";
import { cn } from "@/lib/utils";

/* One card, used in the column and in the drag overlay. */
export function CardBody({ t, dimmed, handle }: { t: TaskCard; dimmed?: boolean; handle?: React.ReactNode }) {
  return (
    <div className={cn("rounded-md border border-line bg-bg p-3 text-sm transition-[border-color,transform,opacity] duration-150 hover:-translate-y-0.5 hover:border-ink/40", dimmed && "opacity-40")}>
      <div className="mb-1 flex items-center gap-2 text-muted">
        <span className="font-mono text-[13px]">{t.key}</span>
        <span>{TYPE_LABEL[t.type]}</span>
        <span className="ml-auto">{handle}</span>
      </div>
      <Link href={`/tasks/${t.key}`} className="mb-3 line-clamp-3 block text-base font-medium leading-snug hover:underline">
        {t.title}
      </Link>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className={cn("font-medium", PRIORITY_TONE[t.priority])}>{PRIORITY_LABEL[t.priority]}</span>
        {t.due_date && (
          <span className={cn(t.overdue ? "font-medium text-sev1" : "text-muted")}>
            {t.overdue ? "Overdue " : "Due "}
            {formatDue(t.due_date)}
          </span>
        )}
        {t.incident_count > 0 && <span className="text-muted">{t.incident_count} incident{t.incident_count > 1 ? "s" : ""}</span>}
        {t.subtask_count > 0 && <span className="text-muted">{t.subtask_count} subtask{t.subtask_count > 1 ? "s" : ""}</span>}
        {t.assignee && (
          <span
            title={t.assignee.full_name}
            aria-label={`Assigned to ${t.assignee.full_name}`}
            className="ml-auto flex size-7 items-center justify-center rounded-full border border-line bg-surface text-xs font-medium"
          >
            {initials(t.assignee.full_name)}
          </span>
        )}
      </div>
    </div>
  );
}

export function GripIcon() {
  return <GripVertical size={16} aria-hidden />;
}
