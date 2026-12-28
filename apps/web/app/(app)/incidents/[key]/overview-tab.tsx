"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import Link from "next/link";

import { api } from "@/lib/api/client";
import { useStages } from "@/features/docs/hooks";
import type { Incident } from "@/lib/api/types";
import { SEVERITIES, SEVERITY_LABEL, formatDuration, formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

import type { Result } from "./use-incident";

const list = (s: string) => s.split(",").map((t) => t.trim()).filter(Boolean);

export function OverviewTab({ inc, patch }: { inc: Incident; patch: (b: Record<string, unknown>) => Promise<Result> }) {
  const me = useMe();
  const [editing, setEditing] = React.useState(false);
  const canWrite = hasRole(me.roles, "monitor");
  const tz = me.timezone;
  const t = (iso: string | null) => (iso ? formatTime(iso, tz) : "Not yet");

  const times: [string, string][] = [
    ["Failed", t(inc.failed_at)],
    ["Detected", t(inc.detected_at)],
    ["Acknowledged", t(inc.acknowledged_at)],
    ["Mitigated", t(inc.mitigated_at)],
    ["Resolved", t(inc.resolved_at)],
    ["Closed", t(inc.closed_at)],
    ["Time to detect", formatDuration(inc.time_to_detect_s)],
    ["Time to resolve", inc.time_to_resolve_s != null ? formatDuration(inc.time_to_resolve_s) : "Not yet"],
  ];

  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_320px]">
      <div className="space-y-8">
        <section>
          <h2 className="mb-3 text-xl">Error message</h2>
          <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-sm bg-surface p-4 font-mono text-sm">{inc.error_message}</pre>
          {inc.error_log && (
            <details className="mt-3">
              <summary className="cursor-pointer text-sm font-medium">Log excerpt</summary>
              <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-sm bg-surface p-4 font-mono text-sm">{inc.error_log}</pre>
            </details>
          )}
        </section>

        {editing ? (
          <EditDetails inc={inc} patch={patch} onDone={() => setEditing(false)} />
        ) : (
          <section>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xl">Details</h2>
              {canWrite && (
                <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
                  Edit details
                </Button>
              )}
            </div>
            <dl className="grid gap-x-8 gap-y-3 md:grid-cols-[180px_1fr]">
              {(
                [
                  ["Failed stage", inc.stage && <Link className="link" href={`/pipelines/${inc.pipeline.slug}/doc`}>{inc.stage.name}, in the pipeline doc</Link>],
                  ["Environment", inc.environment],
                  ["Impact", inc.impact],
                  ["Run id", inc.run_id && <span className="font-mono">{inc.run_id}</span>],
                  ["Run link", inc.run_url && <a className="link break-all" href={inc.run_url} target="_blank" rel="noreferrer noopener">{inc.run_url}</a>],
                  ["Affected", inc.affected_assets.length ? <span className="font-mono">{inc.affected_assets.join(", ")}</span> : null],
                  ["Tags", inc.tags.join(", ")],
                  ["Reported by", `${inc.reporter.full_name}, ${t(inc.created_at)}`],
                ] as [string, React.ReactNode][]
              ).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-sm text-muted">{k}</dt>
                  <dd>{v || <span className="text-muted">Not set</span>}</dd>
                </div>
              ))}
            </dl>
          </section>
        )}
      </div>

      <aside aria-label="Times">
        <h2 className="mb-3 text-xl">Times</h2>
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
          {times.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-muted">{k}</dt>
              <dd className="text-right font-medium">{v}</dd>
            </div>
          ))}
        </dl>
      </aside>
    </div>
  );
}

function EditDetails({ inc, patch, onDone }: { inc: Incident; patch: (b: Record<string, unknown>) => Promise<Result>; onDone: () => void }) {
  const users = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [],
  });
  const [v, setV] = React.useState({
    title: inc.title,
    severity: inc.severity,
    assignee_id: inc.assignee?.id ?? "",
    stage_id: inc.stage?.id ?? "",
    error_message: inc.error_message,
    impact: inc.impact ?? "",
    run_id: inc.run_id ?? "",
    run_url: inc.run_url ?? "",
    affected_assets: inc.affected_assets.join(", "),
    tags: inc.tags.join(", "),
  });
  const stages = useStages(inc.pipeline.id);
  const [res, setRes] = React.useState<Result | null>(null);
  const [busy, setBusy] = React.useState(false);
  const err = (k: string) => (res && !res.ok ? res.fields[k] : undefined);
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setV({ ...v, [k]: e.target.value });

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const r = await patch({
      title: v.title,
      severity: v.severity,
      assignee_id: v.assignee_id || null,
      stage_id: v.stage_id || null,
      error_message: v.error_message,
      impact: v.impact || null,
      run_id: v.run_id || null,
      run_url: v.run_url || null,
      affected_assets: list(v.affected_assets),
      tags: list(v.tags),
    });
    setBusy(false);
    setRes(r);
    if (r.ok) onDone();
  }

  return (
    <form onSubmit={save} className="grid gap-5">
      <h2 className="text-xl">Edit details</h2>
      <Field label="Title" value={v.title} onChange={set("title")} error={err("title")} />
      <div className="grid gap-5 md:grid-cols-2">
        <Select label="Severity" value={v.severity} onChange={set("severity")}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>{SEVERITY_LABEL[s]}</option>
          ))}
        </Select>
        <Select label="Assignee" value={v.assignee_id} onChange={set("assignee_id")} error={err("assignee_id")}>
          <option value="">Unassigned</option>
          {users.data?.filter((u) => u.is_active).map((u) => (
            <option key={u.id} value={u.id}>{u.full_name}</option>
          ))}
        </Select>
      </div>
      {(stages.data?.length ?? 0) > 0 && (
        <Select label="Failed stage" value={v.stage_id} onChange={set("stage_id")} error={err("stage_id")}>
          <option value="">Not sure</option>
          {stages.data?.map((st) => <option key={st.id} value={st.id}>{st.name}</option>)}
        </Select>
      )}
      <Textarea label="Error message" rows={4} className="font-mono text-sm" value={v.error_message} onChange={set("error_message")} error={err("error_message")} />
      <Textarea label="Impact" rows={3} value={v.impact} onChange={set("impact")} />
      <div className="grid gap-5 md:grid-cols-2">
        <Field label="Run id" value={v.run_id} onChange={set("run_id")} />
        <Field label="Run link" type="url" value={v.run_url} onChange={set("run_url")} />
      </div>
      <Field label="Affected tables (comma separated)" value={v.affected_assets} onChange={set("affected_assets")} />
      <Field label="Tags (comma separated)" value={v.tags} onChange={set("tags")} />
      <div className="flex items-center gap-4">
        <Button type="submit" disabled={busy}>Save details</Button>
        <Button type="button" variant="secondary" onClick={onDone}>Cancel</Button>
        <p role="status" className="text-sm text-sev1">{busy ? "Saving…" : res && !res.ok ? res.message : ""}</p>
      </div>
    </form>
  );
}
