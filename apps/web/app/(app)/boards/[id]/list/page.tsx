"use client";

import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { Priority } from "@/lib/api/types";
import { useDebounced } from "@/lib/hooks";
import { useBoardRealtime } from "@/lib/realtime";
import { hasRole } from "@/lib/roles";
import { PRIORITIES, PRIORITY_LABEL, PRIORITY_TONE, TYPE_LABEL, formatDue } from "@/lib/tasks";
import { cn } from "@/lib/utils";

export default function BoardList() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const qc = useQueryClient();
  const canWrite = hasRole(me.roles, "monitor");
  const [q, setQ] = React.useState("");
  const [status, setStatus] = React.useState("");
  const [mine, setMine] = React.useState(false);
  const [overdue, setOverdue] = React.useState(false);
  const [picked, setPicked] = React.useState<Set<string>>(new Set());
  const [msg, setMsg] = React.useState("");
  const dq = useDebounced(q, 250);

  const board = useQuery({ queryKey: ["board-info", id], queryFn: async () => (await api.GET("/api/v1/boards/{ref}", { params: { path: { ref: id } } })).data });
  useBoardRealtime(board.data?.id);
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });

  const list = useInfiniteQuery({
    queryKey: ["tasks", id, dq, status, mine, overdue],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await api.GET("/api/v1/tasks", {
        params: { query: { board: id, q: dq || undefined, status_id: status ? [status] : undefined, assigned_to_me: mine || undefined, overdue: overdue || undefined, limit: 50, cursor: pageParam } },
      });
      if (!r.data) throw new Error("Could not load tasks");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  const allOn = rows.length > 0 && rows.every((r) => picked.has(r.key));

  async function bulk(body: Record<string, unknown>) {
    setMsg("");
    const r = await api.POST("/api/v1/tasks/bulk", { body: { keys: [...picked], ...body } as never });
    if (!r.data) return setMsg(((r.error as { detail?: string })?.detail) ?? "Could not change the selected tasks.");
    setPicked(new Set());
    void qc.invalidateQueries({ queryKey: ["tasks"] });
    void qc.invalidateQueries({ queryKey: ["board"] });
  }
  const sel = "h-10 rounded-sm border border-ink/30 bg-bg px-3 text-sm hover:border-ink";

  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-6">
        <h1 className="text-4xl">{board.data?.name ?? "Board"} list</h1>
        <Button variant="secondary" asChild>
          <Link href={`/boards/${id}`}>Board view</Link>
        </Button>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="sr-only" htmlFor="q">Search tasks</label>
        <input id="q" type="search" placeholder="Search title, description or key" value={q} onChange={(e) => setQ(e.target.value)} className="h-10 w-72 rounded-sm border border-ink/30 px-3 text-sm hover:border-ink" />
        <label className="sr-only" htmlFor="f-status">Status</label>
        <select id="f-status" className={sel} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          {board.data?.statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Assigned to me</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={overdue} onChange={(e) => setOverdue(e.target.checked)} /> Overdue only</label>
      </div>

      {canWrite && picked.size > 0 && (
        <div role="region" aria-label="Bulk edit" className="mb-4 flex flex-wrap items-center gap-3 rounded-md border border-line bg-surface p-3 text-sm">
          <b>{picked.size} selected</b>
          <label className="sr-only" htmlFor="b-assign">Assign to</label>
          <select id="b-assign" className={sel} defaultValue="" onChange={(e) => e.target.value !== "" && void bulk({ assignee_id: e.target.value === "none" ? null : e.target.value })}>
            <option value="" disabled>Assign to…</option>
            <option value="none">Unassigned</option>
            {users.data?.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </select>
          <label className="sr-only" htmlFor="b-prio">Priority</label>
          <select id="b-prio" className={sel} defaultValue="" onChange={(e) => e.target.value && void bulk({ priority: e.target.value as Priority })}>
            <option value="" disabled>Set priority…</option>
            {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
          </select>
          <label className="sr-only" htmlFor="b-status">Status</label>
          <select id="b-status" className={sel} defaultValue="" onChange={(e) => e.target.value && void bulk({ status_id: e.target.value })}>
            <option value="" disabled>Move to…</option>
            {board.data?.statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <Button size="sm" variant="secondary" onClick={() => setPicked(new Set())}>Clear selection</Button>
        </div>
      )}
      <p role="status" className="mb-2 min-h-6 text-sm text-sev1">{msg}</p>

      <div className="overflow-x-auto border-y border-line">
        <table className="w-full min-w-[900px] text-left text-sm">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="w-10 px-3">
                {canWrite && <input type="checkbox" aria-label="Select all shown" checked={allOn} onChange={() => setPicked(allOn ? new Set() : new Set(rows.map((r) => r.key)))} />}
              </th>
              {["Key", "Task", "Status", "Priority", "Assignee", "Due"].map((h) => <th key={h} scope="col" className="h-10 px-3 font-medium">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.key} className="border-b border-line last:border-0 hover:bg-surface">
                <td className="px-3">
                  {canWrite && (
                    <input type="checkbox" aria-label={`Select ${t.key}`} checked={picked.has(t.key)}
                      onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(t.key)) n.delete(t.key); else n.add(t.key); return n; })} />
                  )}
                </td>
                <td className="whitespace-nowrap px-3 py-3 font-mono"><Link href={`/tasks/${t.key}`} className="link">{t.key}</Link></td>
                <td className="max-w-md px-3">
                  <Link href={`/tasks/${t.key}`} className="font-medium hover:underline">{t.title}</Link>
                  <div className="text-muted">{TYPE_LABEL[t.type]}{t.incident_count ? `, ${t.incident_count} incident${t.incident_count > 1 ? "s" : ""}` : ""}</div>
                </td>
                <td className="px-3">{t.status.name}</td>
                <td className={cn("px-3 font-medium", PRIORITY_TONE[t.priority])}>{PRIORITY_LABEL[t.priority]}</td>
                <td className="px-3">{t.assignee?.full_name ?? <span className="text-muted">Unassigned</span>}</td>
                <td className={cn("whitespace-nowrap px-3", t.overdue && "font-medium text-sev1")}>{t.due_date ? `${t.overdue ? "Overdue " : ""}${formatDue(t.due_date)}` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.isPending && <p className="p-6 text-muted">Loading…</p>}
        {!list.isPending && rows.length === 0 && <p className="p-6 text-muted">No task matches.</p>}
      </div>
      {list.hasNextPage && <Button className="mt-6" variant="secondary" onClick={() => list.fetchNextPage()} disabled={list.isFetchingNextPage}>Load more</Button>}
    </>
  );
}
