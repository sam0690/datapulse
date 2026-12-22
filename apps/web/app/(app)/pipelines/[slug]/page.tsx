"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { hasRole } from "@/lib/roles";

export default function PipelineDetail() {
  const { slug } = useParams<{ slug: string }>();
  const me = useMe();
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
            <Badge tone={p.criticality}>{p.criticality}</Badge>
            {p.archived_at && <Badge tone="muted">Archived</Badge>}
          </p>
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
              <Button variant="secondary" onClick={() => confirm(`Archive ${p.name}? History is kept.`) && toggle.mutate(true)}>
                Archive pipeline
              </Button>
            )}
          </div>
        )}
      </div>
      <dl className="grid max-w-3xl gap-x-8 gap-y-4 md:grid-cols-[200px_1fr]">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-sm text-muted">{k}</dt>
            <dd className="mb-2 md:mb-0">{v || <span className="text-muted">Not set</span>}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
