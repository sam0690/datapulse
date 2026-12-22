"use client";

import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { hasRole } from "@/lib/roles";

function useDebounced<T>(value: T, ms: number) {
  const [v, setV] = React.useState(value);
  React.useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export default function PipelinesPage() {
  const me = useMe();
  const qc = useQueryClient();
  const [q, setQ] = React.useState("");
  const [crit, setCrit] = React.useState("");
  const [archived, setArchived] = React.useState(false);
  const [importMsg, setImportMsg] = React.useState("");
  const dq = useDebounced(q, 250);
  const canWrite = hasRole(me.roles, "monitor");

  const teams = useQuery({ queryKey: ["teams"], queryFn: async () => (await api.GET("/api/v1/teams")).data ?? [] });
  const list = useInfiniteQuery({
    queryKey: ["pipelines", dq, crit, archived],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await api.GET("/api/v1/pipelines", {
        params: {
          query: { q: dq || undefined, criticality: crit || undefined, include_archived: archived, limit: 50, cursor: pageParam },
        },
      });
      if (!r.data) throw new Error("Could not load pipelines");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];

  async function onImport(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/v1/pipelines/import-csv", { method: "POST", body: fd, credentials: "include" });
    if (!r.ok) {
      setImportMsg((await r.json().catch(() => null))?.detail ?? "Import failed.");
      return;
    }
    const res = (await r.json()) as { created: number; skipped_existing: number; errors: { row: number; error: string }[] };
    const errs = res.errors.map((x) => `row ${x.row}: ${x.error}`).join("; ");
    setImportMsg(`Created ${res.created}, skipped ${res.skipped_existing} that already exist.${errs ? ` Problems: ${errs}` : ""}`);
    void qc.invalidateQueries({ queryKey: ["pipelines"] });
  }

  return (
    <>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-6">
        <h1 className="text-4xl">Pipelines</h1>
        {canWrite && (
          <div className="flex gap-3">
            <Button variant="secondary" asChild>
              <label className="cursor-pointer">
                Import CSV
                <input type="file" accept=".csv,text/csv" className="sr-only" onChange={onImport} />
              </label>
            </Button>
            <Button asChild>
              <Link href="/pipelines/new">New pipeline</Link>
            </Button>
          </div>
        )}
      </div>

      <div className="mb-6 flex flex-wrap items-center gap-4">
        <label className="sr-only" htmlFor="q">
          Search pipelines
        </label>
        <input
          id="q"
          type="search"
          placeholder="Search name, external id, description"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="h-10 w-full max-w-sm rounded-sm border border-ink/30 px-3 hover:border-ink"
        />
        <label className="sr-only" htmlFor="crit">
          Criticality
        </label>
        <select id="crit" value={crit} onChange={(e) => setCrit(e.target.value)} className="h-10 rounded-sm border border-ink/30 px-3">
          <option value="">All criticality</option>
          {["P1", "P2", "P3", "P4"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived
        </label>
      </div>
      {importMsg && (
        <p role="status" className="mb-6 text-sm">
          {importMsg}
        </p>
      )}

      {list.isError ? (
        <p className="text-sev1">Could not load pipelines. Reload to try again.</p>
      ) : (
        <div className="overflow-x-auto border-y border-line">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="text-muted">
              <tr className="border-b border-line">
                {["Name", "Criticality", "Orchestrator", "Schedule", "Owner team"].map((h) => (
                  <th key={h} scope="col" className="h-10 px-3 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="h-11 border-b border-line last:border-0 hover:bg-surface">
                  <td className="px-3 font-medium">
                    <Link href={`/pipelines/${p.slug}`} className="link text-ink">
                      {p.name}
                    </Link>{" "}
                    {p.archived_at && <Badge tone="muted">Archived</Badge>}
                  </td>
                  <td className="px-3">
                    <Badge tone={p.criticality ?? "P3"}>{p.criticality ?? "P3"}</Badge>
                  </td>
                  <td className="px-3">{p.orchestrator}</td>
                  <td className="px-3 font-mono">{p.schedule}</td>
                  <td className="px-3">{teams.data?.find((t) => t.id === p.owner_team_id)?.name}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.isPending && <p className="p-6 text-muted">Loading…</p>}
          {!list.isPending && rows.length === 0 && (
            <p className="p-6 text-muted">
              {dq || crit ? "No pipeline matches." : "No pipelines yet. Add one, or import a CSV of your list."}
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
