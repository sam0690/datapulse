"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { formatDuration } from "@/lib/incidents";
import { SEVERITY_LABEL } from "@/lib/incidents";
import { hm } from "@/lib/shifts";
import { cn } from "@/lib/utils";

const iso = (d: Date) => d.toISOString().slice(0, 10);
const daysAgo = (n: number) => iso(new Date(Date.now() - n * 86_400_000));
const SEV_TONE = { sev1: "border-sev1 text-sev1", sev2: "border-sev2 text-sev2", sev3: "border-sev3 text-sev3", sev4: "border-line text-muted" } as const;

/* DSH-1..3. Cards, charts, filters. Bars are plain elements: readable by screen readers, no chart library to load. */
export default function Dashboard() {
  const [f, setF] = React.useState({ from: daysAgo(29), to: daysAgo(0), pipeline: "", team: "" });
  const q = { from: f.from, to: f.to, pipeline_id: f.pipeline || undefined, team_id: f.team || undefined };
  const key = [f.from, f.to, f.pipeline, f.team];

  const summary = useQuery({ queryKey: ["dash", "summary", ...key], queryFn: async () => (await api.GET("/api/v1/dashboard/summary", { params: { query: q } })).data });
  const trends = useQuery({ queryKey: ["dash", "trends", ...key], queryFn: async () => (await api.GET("/api/v1/dashboard/trends", { params: { query: q } })).data ?? [] });
  const top = useQuery({ queryKey: ["dash", "top", ...key], queryFn: async () => (await api.GET("/api/v1/dashboard/top-pipelines", { params: { query: q } })).data ?? [] });
  const causes = useQuery({ queryKey: ["dash", "causes", ...key], queryFn: async () => (await api.GET("/api/v1/dashboard/root-causes", { params: { query: q } })).data ?? [] });
  const tasks = useQuery({ queryKey: ["dash", "tasks", ...key], queryFn: async () => (await api.GET("/api/v1/dashboard/tasks", { params: { query: q } })).data });
  const shift = useQuery({ queryKey: ["shifts", "current"], queryFn: async () => (await api.GET("/api/v1/shifts/current")).data ?? [], refetchInterval: 60_000 });
  const pipelines = useQuery({ queryKey: ["pipelines", "picker"], queryFn: async () => (await api.GET("/api/v1/pipelines", { params: { query: { limit: 200 } } })).data?.items ?? [] });
  const teams = useQuery({ queryKey: ["teams"], queryFn: async () => (await api.GET("/api/v1/teams")).data ?? [] });

  const s = summary.data;
  const onNow = shift.data ?? [];
  const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
  const dur = (v: number | null | undefined) => (v == null ? "–" : formatDuration(v));

  return (
    <>
      <h1 className="mb-8 text-4xl">Dashboard</h1>

      <form className="mb-10 grid gap-4 md:grid-cols-[repeat(4,1fr)_auto] md:items-end" onSubmit={(e) => e.preventDefault()} aria-label="Filters">
        <Field label="From" type="date" value={f.from} max={f.to} onChange={(e) => setF({ ...f, from: e.target.value })} />
        <Field label="To" type="date" value={f.to} min={f.from} max={daysAgo(0)} onChange={(e) => setF({ ...f, to: e.target.value })} />
        <Select label="Pipeline" value={f.pipeline} onChange={(e) => setF({ ...f, pipeline: e.target.value })}>
          <option value="">All pipelines</option>
          {pipelines.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </Select>
        <Select label="Team" value={f.team} onChange={(e) => setF({ ...f, team: e.target.value })}>
          <option value="">All teams</option>
          {teams.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <div className="flex gap-2">
          {[7, 30, 90].map((n) => <Button key={n} type="button" size="sm" variant="secondary" onClick={() => setF({ ...f, from: daysAgo(n - 1), to: daysAgo(0) })}>{n}d</Button>)}
        </div>
      </form>

      <section aria-label="Open incidents" className="mb-10 grid grid-cols-2 gap-4 md:grid-cols-5">
        {(["sev1", "sev2", "sev3", "sev4"] as const).map((sev) => (
          <Link key={sev} href={`/incidents?severity=${sev}`} className={cn("rounded-sm border p-4 hover:bg-surface", SEV_TONE[sev])}>
            <span className="block text-3xl font-medium" data-testid={`open-${sev}`}>{s?.open_by_severity[sev] ?? "–"}</span>
            <span className="text-sm">Open {SEVERITY_LABEL[sev]}</span>
          </Link>
        ))}
        <div className="rounded-sm border border-line p-4" data-testid="on-shift-card">
          <span className="block text-sm text-muted">On shift now</span>
          {onNow.length ? (
            onNow.map((cur) => (
              <div key={cur.id} className="mb-2 last:mb-0">
                <span className="block text-lg font-medium">{cur.name}</span>
                <span className="block text-sm">{cur.primary?.full_name ?? "No primary"}</span>
                <span className="block text-xs text-muted">until {hm(cur.ends_at, cur.timezone)}</span>
              </div>
            ))
          ) : <span className="text-muted">Nobody</span>}
        </div>
      </section>

      <section aria-label="Key figures" className="mb-12 grid grid-cols-2 gap-x-8 gap-y-6 border-y border-line py-6 md:grid-cols-4 lg:grid-cols-7">
        {([
          ["Today", s?.today], ["Last 7 days", s?.last_7d], ["Last 30 days", s?.last_30d],
          ["In range", s?.incidents], ["Mean time to resolve", dur(s?.mttr_s)], ["Mean time to detect", dur(s?.mttd_s)], ["Repeat rate", pct(s?.recurring_rate)],
        ] as [string, string | number | undefined][]).map(([k, v]) => (
          <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="text-2xl font-medium">{v ?? "–"}</dd></div>
        ))}
      </section>

      <div className="grid gap-12 lg:grid-cols-2">
        <Panel title="Incidents over time" empty={!trends.data?.some((t) => t.incidents)}>
          <Trend points={trends.data ?? []} />
        </Panel>
        <Panel title="Top failing pipelines" empty={!top.data?.length}>
          <Bars rows={(top.data ?? []).map((t) => ({ label: t.name, href: `/pipelines/${t.slug}`, value: t.incidents, note: t.mttr_s != null ? `MTTR ${formatDuration(t.mttr_s)}` : "none resolved" }))} />
        </Panel>
        <Panel title="Root cause categories" empty={!causes.data?.length}>
          <Bars rows={(causes.data ?? []).map((c) => ({ label: c.cause, value: c.incidents }))} />
        </Panel>
        <Panel title="Tasks by status" empty={!tasks.data?.by_status.length}>
          <Bars rows={(tasks.data?.by_status ?? []).map((t) => ({ label: t.status, value: t.count }))} />
        </Panel>
      </div>

      <section aria-labelledby="od" className="mt-12">
        <h2 id="od" className="mb-3 text-2xl">Overdue tasks{tasks.data ? ` (${tasks.data.overdue_count})` : ""}</h2>
        <ul className="divide-y divide-line border-y border-line text-sm">
          {tasks.data?.overdue.map((t) => (
            <li key={t.key} className="flex flex-wrap gap-3 py-2">
              <Link href={`/tasks/${t.key}`} className="link font-mono">{t.key}</Link>
              <span className="min-w-0 flex-1 truncate">{t.title}</span>
              <span className="text-muted">{t.assignee ?? "Unassigned"}</span>
              <span className="font-medium text-sev1">due {t.due_date}</span>
            </li>
          ))}
          {tasks.data?.overdue.length === 0 && <li className="py-3 text-muted">Nothing is overdue.</li>}
        </ul>
      </section>
    </>
  );
}

function Panel({ title, empty, children }: { title: string; empty: boolean; children: React.ReactNode }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-4 text-2xl">{title}</h2>
      {empty ? <p className="text-muted">No data for these filters.</p> : children}
    </section>
  );
}

/* One bar per day. The number sits in the title and in a visually hidden table-like list for screen readers. */
function Trend({ points }: { points: { day: string; incidents: number; resolved: number }[] }) {
  const max = Math.max(1, ...points.map((p) => p.incidents));
  return (
    <div>
      <div className="flex h-40 items-end gap-px border-b border-line" role="img" aria-label={`Incidents per day, ${points.reduce((a, p) => a + p.incidents, 0)} in total`} data-testid="trend">
        {points.map((p) => (
          <div key={p.day} title={`${p.day}: ${p.incidents} incidents, ${p.resolved} resolved`} className="flex-1 bg-ink/80 hover:bg-action" style={{ height: `${(p.incidents / max) * 100}%`, minHeight: p.incidents ? 2 : 0 }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted"><span>{points[0]?.day}</span><span>{points[points.length - 1]?.day}</span></div>
    </div>
  );
}

function Bars({ rows }: { rows: { label: string; value: number; href?: string; note?: string }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid gap-2 text-sm">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3">
          {r.href ? <Link href={r.href} className="link truncate">{r.label}</Link> : <span className="truncate">{r.label}</span>}
          <span className="h-3 bg-surface"><span className="block h-full bg-ink/80" style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="text-right"><span className="font-medium">{r.value}</span>{r.note && <span className="ml-2 text-muted">{r.note}</span>}</span>
        </li>
      ))}
    </ul>
  );
}
