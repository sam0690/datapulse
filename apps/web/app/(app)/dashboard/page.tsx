"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { OPEN_STATES, SEVERITIES, SEVERITY_LABEL, formatDuration } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";
import { dayLabel, hm } from "@/lib/shifts";
import { cn } from "@/lib/utils";

import { Bars, Card, LoadError, Skeleton, Trend } from "./parts";

const iso = (d: Date) => d.toISOString().slice(0, 10);
const daysAgo = (n: number) => iso(new Date(Date.now() - n * 86_400_000));
const rangeOk = (from: string, to: string) => !!from && !!to && from <= to && Date.parse(to) - Date.parse(from) <= 365 * 86_400_000;
const SEV_TONE = {
  sev1: "border-t-sev1 text-sev1",
  sev2: "border-t-sev2 text-sev2",
  sev3: "border-t-sev3 text-sev3",
  sev4: "border-t-sev4 text-sev4",
} as const;

/* openapi-fetch does not throw on HTTP errors; React Query needs it to. */
async function unwrap<T>(req: Promise<{ data?: T }>): Promise<T> {
  const { data } = await req;
  if (data === undefined) throw new Error("Request failed");
  return data;
}

const LIVE = { refetchInterval: 60_000, placeholderData: keepPreviousData } as const;

/* DSH-1..3. What needs action first (live, pipeline and team filters), then trends (also by date). */
export default function Dashboard() {
  const me = useMe();
  const [pipeline, setPipeline] = React.useState("");
  const [team, setTeam] = React.useState("");
  const [draft, setDraft] = React.useState({ from: daysAgo(29), to: daysAgo(0) });
  const [range, setRange] = React.useState(draft);
  const setDates = (next: typeof draft) => {
    setDraft(next);
    if (rangeOk(next.from, next.to)) setRange(next); // a half-typed or too long range keeps the last good one
  };

  const scope = { pipeline_id: pipeline || undefined, team_id: team || undefined };
  const q = { ...scope, from: range.from, to: range.to };
  const key = [range.from, range.to, pipeline, team];

  const summary = useQuery({ queryKey: ["dash", "summary", ...key], queryFn: () => unwrap(api.GET("/api/v1/dashboard/summary", { params: { query: q } })), ...LIVE });
  const queue = useQuery({
    queryKey: ["incidents", "dash", pipeline, team],
    queryFn: () => unwrap(api.GET("/api/v1/incidents", { params: { query: { ...scope, status: OPEN_STATES, sort: "severity", limit: 8 } } })),
    ...LIVE,
  });
  const tasks = useQuery({ queryKey: ["dash", "tasks", pipeline, team], queryFn: () => unwrap(api.GET("/api/v1/dashboard/tasks", { params: { query: scope } })), ...LIVE });
  const shift = useQuery({ queryKey: ["shifts", "current", "dash"], // not the sidebar chip's key: it turns errors into []
    queryFn: () => unwrap(api.GET("/api/v1/shifts/current")), ...LIVE });
  const trends = useQuery({ queryKey: ["dash", "trends", ...key], queryFn: () => unwrap(api.GET("/api/v1/dashboard/trends", { params: { query: q } })), placeholderData: keepPreviousData });
  const top = useQuery({ queryKey: ["dash", "top", ...key], queryFn: () => unwrap(api.GET("/api/v1/dashboard/top-pipelines", { params: { query: q } })), placeholderData: keepPreviousData });
  const causes = useQuery({ queryKey: ["dash", "causes", ...key], queryFn: () => unwrap(api.GET("/api/v1/dashboard/root-causes", { params: { query: q } })), placeholderData: keepPreviousData });
  const pipelines = useQuery({ queryKey: ["pipelines", "picker"], queryFn: async () => (await api.GET("/api/v1/pipelines", { params: { query: { limit: 200 } } })).data?.items ?? [] });
  const teams = useQuery({ queryKey: ["teams"], queryFn: async () => (await api.GET("/api/v1/teams")).data ?? [] });

  const s = summary.data;
  const open = s ? SEVERITIES.reduce((a, sev) => a + (s.open_by_severity[sev] ?? 0), 0) : undefined;
  const incidentsHref = (extra: Record<string, string>) =>
    `/incidents?${new URLSearchParams({ status: "active", ...extra, ...(pipeline ? { pipeline } : {}) })}`;

  return (
    <div className="dash">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl">Dashboard</h1>
          <p className="mt-1 text-sm text-muted">
            {s ? `${open} open · ${s.open_by_severity.sev1 ?? 0} Sev 1 · today ${s.today} · last 7 days ${s.last_7d} · last 30 days ${s.last_30d}` : summary.isError ? "Figures unavailable" : "Loading figures…"}
          </p>
        </div>
        <form className="flex w-full flex-wrap items-end gap-3 sm:w-auto" onSubmit={(e) => e.preventDefault()} aria-label="Filters">
          <div className="min-w-0 flex-1 sm:w-48 sm:flex-none">
            <Select label="Pipeline" className="h-11 w-full text-sm sm:h-10" value={pipeline} onChange={(e) => setPipeline(e.target.value)}>
              <option value="">All pipelines</option>
              {pipelines.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </div>
          <div className="min-w-0 flex-1 sm:w-44 sm:flex-none">
            <Select label="Team" className="h-11 w-full text-sm sm:h-10" value={team} onChange={(e) => setTeam(e.target.value)}>
              <option value="">All teams</option>
              {teams.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </div>
          {hasRole(me.roles, "monitor") && (
            <Button asChild className="h-11 w-full sm:h-10 sm:w-auto">
              <Link href="/incidents/new">Log incident</Link>
            </Button>
          )}
        </form>
      </div>

      {summary.isError && <div className="mb-3"><LoadError retry={() => void summary.refetch()} /></div>}
      <section aria-label="Open incidents" className={cn("mb-4 grid grid-cols-2 gap-4 lg:grid-cols-4", summary.isPlaceholderData && "opacity-60")}>
        {SEVERITIES.map((sev) => {
          const n = s?.open_by_severity[sev];
          return (
            <Link key={sev} href={incidentsHref({ severity: sev })} className={cn("dash-card border-t-4 p-4 hover:border-x-action hover:border-b-action", n ? SEV_TONE[sev] : "text-muted")}>
              <span className="block font-mono text-[40px] font-medium leading-none tabular-nums" data-testid={`open-${sev}`}>{n ?? "–"}</span>
              <span className="mt-2 block text-sm font-medium text-ink">Open {SEVERITY_LABEL[sev]}</span>
            </Link>
          );
        })}
      </section>

      <div className="mb-10 grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card
          title="Needs action"
          query={queue}
          empty={(d) => !d.items.length}
          emptyText="No open incidents."
          aside={<Link href={incidentsHref({})} className="link text-sm">View all{open ? ` ${open}` : ""}</Link>}
        >
          {(d) => (
            <ul className="-mx-5 -mb-2 divide-y divide-line border-t border-line">
              {d.items.map((i) => (
                <li key={i.key}>
                  <Link href={`/incidents/${i.key}`} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 hover:bg-surface">
                    <SeverityBadge severity={i.severity} />
                    <span className="min-w-0 flex-1 basis-48">
                      <span className="line-clamp-2 font-medium sm:line-clamp-1">{i.title}</span>
                      <span className="block truncate text-sm text-muted">
                        <span className="font-mono">{i.key}</span> · {i.pipeline.name} · {i.assignee?.full_name ?? "Unassigned"}
                      </span>
                    </span>
                    <StatusPill status={i.status} />
                    <span className="ml-auto w-24 text-right font-mono text-sm text-muted" title="Time since failure">
                      {formatDuration((Date.now() - Date.parse(i.failed_at)) / 1000)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="grid min-w-0 grid-cols-1 gap-4">
          <Card title="On shift now" testId="on-shift-card" query={shift} empty={(d) => !d.length} emptyText="Nobody is on shift.">
            {(d) => (
              <ul className="grid grid-cols-1 gap-4">
                {d.map((cur) => (
                  <li key={cur.id}>
                    <p className="m-0 flex justify-between gap-2 text-sm text-muted"><span>{cur.name}</span><span>until {hm(cur.ends_at, cur.timezone)}</span></p>
                    <p className="m-0 font-medium">{cur.primary?.full_name ?? "No primary"}</p>
                    <p className="m-0 text-sm text-muted">{cur.assignees.filter((a) => !a.is_primary).map((a) => a.user.full_name).join(", ")}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title={tasks.data ? `Overdue tasks (${tasks.data.overdue_count})` : "Overdue tasks"} query={tasks} empty={(d) => !d.overdue.length} emptyText="Nothing is overdue.">
            {(d) => (
              <ul className="grid grid-cols-1 gap-3 text-sm">
                {d.overdue.map((t) => (
                  <li key={t.key}>
                    <Link href={`/tasks/${t.key}`} className="block truncate font-medium hover:underline">{t.title}</Link>
                    <span className="flex flex-wrap gap-x-2 text-muted">
                      <span className="font-mono">{t.key}</span>
                      <span>{t.assignee ?? "Unassigned"}</span>
                      <span className="ml-auto font-medium text-sev1">due {dayLabel(t.due_date)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <section aria-labelledby="trends">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 id="trends" className="text-2xl">Trends</h2>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <div role="group" aria-label="Quick range" className="flex gap-1 rounded-md border border-line bg-bg p-1">
              {[7, 30, 90].map((n) => {
                const on = draft.from === daysAgo(n - 1) && draft.to === daysAgo(0);
                return (
                  <button key={n} type="button" aria-pressed={on} onClick={() => setDates({ from: daysAgo(n - 1), to: daysAgo(0) })}
                    className={cn("h-11 rounded-sm px-3 font-medium sm:h-8", on ? "bg-action text-action-ink" : "hover:bg-surface")}>
                    {n}d
                  </button>
                );
              })}
            </div>
            {(["from", "to"] as const).map((k) => (
              <label key={k} className="flex items-center gap-2 capitalize">
                {k}
                <input type="date" value={draft[k]} max={k === "from" ? draft.to : daysAgo(0)} min={k === "to" ? draft.from : undefined}
                  onChange={(e) => setDates({ ...draft, [k]: e.target.value })} className="h-11 rounded-sm border border-line bg-bg px-2 sm:h-10" />
              </label>
            ))}
          </div>
        </div>
        {!rangeOk(draft.from, draft.to) && <p role="alert" className="mb-3 text-sm text-sev1">Pick both dates, at most one year apart. Showing the last valid range.</p>}

        <dl className="dash-card mb-4 grid grid-cols-2 gap-4 p-5 md:grid-cols-4">
          {([
            ["Incidents in range", s?.incidents, s ? `${s.resolved} resolved` : ""],
            ["Mean time to resolve", s && (s.mttr_s == null ? "–" : formatDuration(s.mttr_s))],
            ["Mean time to detect", s && (s.mttd_s == null ? "–" : formatDuration(s.mttd_s))],
            ["Repeat rate", s && (s.recurring_rate == null ? "–" : `${Math.round(s.recurring_rate * 100)}%`)],
          ] as [string, React.ReactNode, string?][]).map(([k, v, note]) => (
            <div key={k}>
              <dt className="text-sm text-muted">{k}</dt>
              <dd className="m-0 font-mono text-lg font-medium tabular-nums sm:text-2xl">{v ?? (summary.isError ? "–" : <Skeleton className="h-8 w-20" />)}</dd>
              {note && <dd className="m-0 text-xs text-muted">{note}</dd>}
            </div>
          ))}
        </dl>

        <Card title="Incidents over time" className="mb-4" query={trends} empty={(d) => !d.some((t) => t.incidents || t.resolved)}>
          {(d) => <Trend points={d} />}
        </Card>

        <div className="grid items-start gap-4 lg:grid-cols-3">
          <Card title="Top failing pipelines" query={top} empty={(d) => !d.length}>
            {(d) => <Bars rows={d.map((t) => ({ label: t.name, href: `/pipelines/${t.slug}`, value: t.incidents, note: t.mttr_s != null ? `MTTR ${formatDuration(t.mttr_s)}` : "none resolved" }))} />}
          </Card>
          <Card title="Root cause categories" query={causes} empty={(d) => !d.length}>
            {(d) => <Bars rows={d.map((c) => ({ label: c.cause, value: c.incidents }))} />}
          </Card>
          <Card title="Tasks by status" query={tasks} empty={(d) => !d.by_status.length}>
            {(d) => <Bars rows={d.by_status.map((t) => ({ label: t.status, value: t.count }))} />}
          </Card>
        </div>
      </section>
    </div>
  );
}
