"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useMe } from "@/components/shell/user-context";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { api } from "@/lib/api/client";
import { formatTime } from "@/lib/incidents";
import { PRIORITY_LABEL, PRIORITY_TONE, formatDue } from "@/lib/tasks";
import { cn } from "@/lib/utils";

/* Everything assigned to me, nothing else. Overdue first. */
export default function MyWork() {
  const me = useMe();
  const incidents = useQuery({
    queryKey: ["incidents", "mine"],
    queryFn: async () => (await api.GET("/api/v1/incidents", { params: { query: { assignee_id: me.id, status: ["open", "investigating", "mitigated", "reopened"], limit: 100 } } })).data?.items ?? [],
  });
  const tasks = useQuery({
    queryKey: ["tasks", "mine"],
    queryFn: async () => {
      const items = (await api.GET("/api/v1/tasks", { params: { query: { assigned_to_me: true, limit: 200 } } })).data?.items ?? [];
      return items.filter((t) => t.status.category !== "done").sort((a, b) => Number(b.overdue) - Number(a.overdue) || (a.due_date ?? "9").localeCompare(b.due_date ?? "9"));
    },
  });
  return (
    <>
      <h1 className="mb-12 text-4xl">My work</h1>
      <div className="grid gap-16 lg:grid-cols-2">
        <section aria-labelledby="mi">
          <h2 id="mi" className="mb-4 text-2xl">My incidents</h2>
          <ul className="divide-y divide-line border-y border-line">
            {incidents.data?.map((i) => (
              <li key={i.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <Link href={`/incidents/${i.key}`} className="link font-mono">{i.key}</Link>
                <span className="min-w-0 flex-1 truncate">{i.title}</span>
                <SeverityBadge severity={i.severity} />
                <StatusPill status={i.status} />
                <span className="text-muted">{formatTime(i.failed_at, me.timezone)}</span>
              </li>
            ))}
            {incidents.data?.length === 0 && <li className="py-4 text-muted">No open incidents assigned to you.</li>}
          </ul>
        </section>
        <section aria-labelledby="mt">
          <h2 id="mt" className="mb-4 text-2xl">My tasks</h2>
          <ul className="divide-y divide-line border-y border-line">
            {tasks.data?.map((t) => (
              <li key={t.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <Link href={`/tasks/${t.key}`} className="link font-mono">{t.key}</Link>
                <span className="min-w-0 flex-1 truncate">{t.title}</span>
                <span className="text-muted">{t.status.name}</span>
                <span className={cn("font-medium", PRIORITY_TONE[t.priority])}>{PRIORITY_LABEL[t.priority]}</span>
                {t.due_date && <span className={cn(t.overdue ? "font-medium text-sev1" : "text-muted")}>{t.overdue ? "Overdue " : "Due "}{formatDue(t.due_date)}</span>}
              </li>
            ))}
            {tasks.data?.length === 0 && <li className="py-4 text-muted">No open tasks assigned to you.</li>}
          </ul>
        </section>
      </div>
    </>
  );
}
