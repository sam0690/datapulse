"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { api } from "@/lib/api/client";
import type { IncidentStatus, Severity } from "@/lib/api/types";
import { useDebounced } from "@/lib/hooks";
import { OPEN_STATES, SEVERITIES, SEVERITY_LABEL, STATUS_LABEL, STATUSES, formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

function IncidentsInner() {
  const me = useMe();
  const params = useSearchParams();
  const initialPipeline = params.get("pipeline") ?? "";
  const initialSeverity = (["sev1", "sev2", "sev3", "sev4"].includes(params.get("severity") ?? "") ? params.get("severity") : "") as "" | Severity;
  const [q, setQ] = React.useState("");
  const [status, setStatus] = React.useState<"" | "active" | IncidentStatus>(
    // A pipeline link shows its whole history; dashboard links ask for open ones only, to match their counts.
    initialPipeline && !initialSeverity && params.get("status") !== "active" ? "" : "active",
  );
  const [severity, setSeverity] = React.useState<"" | Severity>(initialSeverity);
  const [pipelineId, setPipelineId] = React.useState(initialPipeline);
  const [mine, setMine] = React.useState(false);
  const [sort, setSort] = React.useState<"newest" | "oldest" | "severity" | "relevance">("newest");
  const dq = useDebounced(q, 250);

  const pipelines = useQuery({
    queryKey: ["pipelines", "picker"],
    queryFn: async () => (await api.GET("/api/v1/pipelines", { params: { query: { limit: 200 } } })).data?.items ?? [],
  });
  const list = useInfiniteQuery({
    queryKey: ["incidents", dq, status, severity, pipelineId, mine, sort],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await api.GET("/api/v1/incidents", {
        params: {
          query: {
            q: dq || undefined,
            status: status === "active" ? OPEN_STATES : status ? [status] : undefined,
            severity: severity ? [severity] : undefined,
            pipeline_id: pipelineId || undefined,
            assignee_id: mine ? me.id : undefined,
            sort: dq || sort !== "relevance" ? sort : "newest",
            limit: 50,
            cursor: pageParam,
          },
        },
      });
      if (!r.data) throw new Error("Could not load incidents");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  const sel = "h-10 rounded-sm border border-ink/30 bg-bg px-3 text-sm hover:border-ink";

  return (
    <>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
        <h1 className="text-4xl">Incidents</h1>
        {hasRole(me.roles, "monitor") && (
          <Button asChild>
            <Link href="/incidents/new">Log incident</Link>
          </Button>
        )}
      </div>

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <label className="sr-only" htmlFor="q">
          Search incidents
        </label>
        <input
          id="q"
          type="search"
          placeholder="Search error text, cause, fix, comments or INC-1042"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            if (e.target.value) setSort("relevance");
          }}
          className="h-10 w-full max-w-md rounded-sm border border-ink/30 px-3 text-sm hover:border-ink"
        />
        <label className="sr-only" htmlFor="f-status">Status</label>
        <select id="f-status" className={sel} value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
          <option value="active">Not resolved</option>
          <option value="">Any status</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{STATUS_LABEL[s]}</option>
          ))}
        </select>
        <label className="sr-only" htmlFor="f-sev">Severity</label>
        <select id="f-sev" className={sel} value={severity} onChange={(e) => setSeverity(e.target.value as typeof severity)}>
          <option value="">Any severity</option>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>{SEVERITY_LABEL[s]}</option>
          ))}
        </select>
        <label className="sr-only" htmlFor="f-pipe">Pipeline</label>
        <select id="f-pipe" className={`${sel} max-w-56`} value={pipelineId} onChange={(e) => setPipelineId(e.target.value)}>
          <option value="">All pipelines</option>
          {pipelines.data?.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Assigned to me
        </label>
        <label className="sr-only" htmlFor="f-sort">Sort</label>
        <select id="f-sort" className={`${sel} ml-auto`} value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="severity">Most severe first</option>
          {dq && <option value="relevance">Best match</option>}
        </select>
      </div>

      {list.isError ? (
        <p className="text-sev1">Could not load incidents. Reload to try again.</p>
      ) : (
        <div className="overflow-x-auto border-y border-line">
          <table className="w-full min-w-[860px] text-left text-sm">
            <thead className="text-muted">
              <tr className="border-b border-line">
                {["Key", "Incident", "Severity", "Status", "Assignee", "Failed", "Repeats"].map((h) => (
                  <th key={h} scope="col" className="h-10 px-3 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.key} className="border-b border-line last:border-0 hover:bg-surface">
                  <td className="whitespace-nowrap px-3 py-3 font-mono">
                    <Link href={`/incidents/${i.key}`} className="link">{i.key}</Link>
                  </td>
                  <td className="max-w-md px-3 py-3">
                    <Link href={`/incidents/${i.key}`} className="font-medium hover:underline">{i.title}</Link>
                    <div className="truncate text-muted">{i.pipeline.name}</div>
                  </td>
                  <td className="px-3"><SeverityBadge severity={i.severity} /></td>
                  <td className="px-3"><StatusPill status={i.status} /></td>
                  <td className="px-3">{i.assignee?.full_name ?? <span className="text-muted">Unassigned</span>}</td>
                  <td className="whitespace-nowrap px-3">{formatTime(i.failed_at, me.timezone)}</td>
                  <td className="px-3 font-mono">{i.recurrence_count > 1 ? `${i.recurrence_count}×` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.isPending && <p className="p-6 text-muted">Loading…</p>}
          {!list.isPending && rows.length === 0 && (
            <p className="p-6 text-muted">
              {dq || severity || pipelineId || mine ? "No incident matches these filters." : "Nothing here. Log the first incident."}
            </p>
          )}
        </div>
      )}
      {list.hasNextPage && (
        <Button className="mt-6" variant="secondary" onClick={() => list.fetchNextPage()} disabled={list.isFetchingNextPage}>
          Load more
        </Button>
      )}
    </>
  );
}

export default function IncidentsPage() {
  return (
    <React.Suspense>
      <IncidentsInner />
    </React.Suspense>
  );
}
