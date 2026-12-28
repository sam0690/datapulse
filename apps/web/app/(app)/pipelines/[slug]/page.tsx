"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { api } from "@/lib/api/client";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { formatDuration, formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

export default function PipelineDetail() {
  const ask = useConfirm();
  const { slug } = useParams<{ slug: string }>();
  const me = useMe();
  const router = useRouter();
  const [msg, setMsg] = React.useState("");
  const qc = useQueryClient();
  const { data: p, isPending } = useQuery({
    queryKey: ["pipeline", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}", { params: { path: { ref: slug } } })).data,
  });
  const teams = useQuery({ queryKey: ["teams"], queryFn: async () => (await api.GET("/api/v1/teams")).data ?? [] });
  const users = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [],
  });
  const stats = useQuery({
    queryKey: ["pipeline-stats", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}/stats", { params: { path: { ref: slug } } })).data,
  });
  const toggle = useMutation({
    mutationFn: async (archive: boolean) =>
      archive
        ? api.DELETE("/api/v1/pipelines/{ref}", { params: { path: { ref: slug } } })
        : api.POST("/api/v1/pipelines/{ref}/restore", { params: { path: { ref: slug } } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["pipeline", slug] });
      void qc.invalidateQueries({ queryKey: ["pipelines"] });
    },
  });

  async function remove(name: string) {
    if (!(await ask({ title: `Delete ${name}?`, body: "This is permanent. Its flow doc goes too, and tasks for it stay without a pipeline. To keep the history, archive it instead.", action: "Delete pipeline" }))) return;
    setMsg("");
    const r = await api.DELETE("/api/v1/pipelines/{ref}/permanent", { params: { path: { ref: slug } } });
    if (!r.response.ok) return setMsg((r.error as { detail?: string } | undefined)?.detail ?? "Could not delete the pipeline.");
    router.push("/pipelines");
    // not this pipeline's own queries: the page is still on screen and would flash "not found"
    void qc.invalidateQueries({ predicate: (q) => q.queryKey[1] !== slug });
  }

  if (isPending) return <p className="text-muted">Loading…</p>;
  if (!p) return <p>Pipeline not found.</p>;

  const team = teams.data?.find((t) => t.id === p.owner_team_id)?.name;
  const owner = users.data?.find((u) => u.id === p.owner_user_id)?.full_name;
  const rows: [string, React.ReactNode][] = [
    ["Description", p.description],
    ["Owner team", team],
    ["Owner", owner],
    ["Orchestrator", p.orchestrator],
    ["External id", p.external_id && <span className="font-mono">{p.external_id}</span>],
    ["Schedule", p.schedule && <span className="font-mono">{p.schedule}</span>],
    ["Source", p.source_system],
    ["Target", p.target_system],
    ["Tags", p.tags?.length ? p.tags.join(", ") : null],
  ];

  return (
    <>
      <p className="mb-4 text-sm">
        <Link href="/pipelines" className="link">
          Pipelines
        </Link>
      </p>
      <div className="mb-12 flex flex-wrap items-start justify-between gap-6">
        <div>
          <h1 className="text-4xl">{p.name}</h1>
          <p className="mt-3 flex items-center gap-2">
            <Badge tone={p.criticality ?? "P3"}>{p.criticality ?? "P3"}</Badge>
            {p.archived_at && <Badge tone="muted">Archived</Badge>}
          </p>
        </div>
        <div className="flex gap-3">
          <Button asChild variant="secondary"><Link href={`/pipelines/${p.slug}/doc`}>Flow doc</Link></Button>
        </div>
        {hasRole(me.roles, "monitor") && (
          <div className="flex gap-3">
            {!p.archived_at && (
              <Button asChild>
                <Link href={`/pipelines/${p.slug}/edit`}>Edit pipeline</Link>
              </Button>
            )}
            {p.archived_at ? (
              hasRole(me.roles, "lead") && (
                <Button variant="secondary" onClick={() => toggle.mutate(false)}>
                  Restore pipeline
                </Button>
              )
            ) : (
              <Button variant="secondary" onClick={async () => (await ask({ title: `Archive ${p.name}?`, body: "History is kept.", action: "Archive" })) && toggle.mutate(true)}>
                Archive pipeline
              </Button>
            )}
            {hasRole(me.roles, "admin") && (
              <Button variant="secondary" onClick={() => void remove(p.name)}>Delete pipeline</Button>
            )}
          </div>
        )}
        <p role="status" className="w-full text-sm text-sev1 empty:hidden">{msg}</p>
      </div>
      <dl className="grid max-w-3xl gap-x-8 gap-y-4 md:grid-cols-[200px_1fr]">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-sm text-muted">{k}</dt>
            <dd className="mb-2 md:mb-0">{v || <span className="text-muted">Not set</span>}</dd>
          </div>
        ))}
      </dl>

      {stats.data && (
        <section className="mt-16" aria-labelledby="inc-h">
          <h2 id="inc-h" className="mb-6 text-2xl">Incidents</h2>
          <dl className="mb-10 grid max-w-3xl grid-cols-2 gap-6 md:grid-cols-4">
            {(
              [
                ["Total", stats.data.incident_count],
                ["Open now", stats.data.open_count],
                ["Last 30 days", stats.data.last_30d_count],
                ["Mean time to resolve", stats.data.mttr_seconds != null ? formatDuration(stats.data.mttr_seconds) : "No data"],
              ] as [string, React.ReactNode][]
            ).map(([k, v]) => (
              <div key={k}>
                <dt className="text-sm text-muted">{k}</dt>
                <dd className="text-3xl font-medium tracking-tight">{v}</dd>
              </div>
            ))}
          </dl>

          {stats.data.incident_count === 0 ? (
            <p className="text-muted">No incidents logged for this pipeline.</p>
          ) : (
            <div className="grid gap-12 lg:grid-cols-2">
              <div>
                <h3 className="mb-3 text-lg">Causes and repeats</h3>
                <table className="w-full text-sm">
                  <thead className="text-left text-muted">
                    <tr className="border-b border-line">
                      <th scope="col" className="h-10 font-medium">Cause</th>
                      <th scope="col" className="font-medium">Incidents</th>
                      <th scope="col" className="font-medium">Repeats</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.data.by_cause.map((c) => (
                      <tr key={c.cause} className="h-11 border-b border-line last:border-0">
                        <td>{c.cause.replaceAll("_", " ")}</td>
                        <td className="font-mono">{c.incidents}</td>
                        <td className="font-mono">{c.repeats}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <h3 className="mb-3 text-lg">Recent incidents</h3>
                <ul className="divide-y divide-line border-y border-line">
                  {stats.data.recent.map((i) => (
                    <li key={i.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                      <Link href={`/incidents/${i.key}`} className="link font-mono">{i.key}</Link>
                      <span className="min-w-0 flex-1 truncate">{i.title}</span>
                      <SeverityBadge severity={i.severity as "sev1"} />
                      <StatusPill status={i.status as "open"} />
                      <span className="text-muted">{formatTime(i.failed_at, me.timezone)}</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-4 text-sm">
                  <Link className="link" href={`/incidents?pipeline=${p.id}`}>See all incidents for this pipeline</Link>
                </p>
              </div>
            </div>
          )}
        </section>
      )}
    </>
  );
}
