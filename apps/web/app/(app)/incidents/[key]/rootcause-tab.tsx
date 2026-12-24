"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Markdown } from "@/components/ui/markdown";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { Incident, IncidentLink } from "@/lib/api/types";
import { FIX_LABEL, FIX_TYPES } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

import type { Result } from "./use-incident";

export function RootCauseTab({
  inc,
  patch,
  reuseFix,
}: {
  inc: Incident;
  patch: (b: Record<string, unknown>) => Promise<Result>;
  reuseFix: (overwrite: boolean) => Promise<Result>;
}) {
  const ask = useConfirm();
  const me = useMe();
  const canWrite = hasRole(me.roles, "monitor");
  const [editing, setEditing] = React.useState(false);
  const [msg, setMsg] = React.useState("");

  const links = useQuery({
    queryKey: ["incident-links", inc.key],
    queryFn: async () => (await api.GET("/api/v1/incidents/{key}/links", { params: { path: { key: inc.key } } })).data ?? [],
  });
  const parent: IncidentLink | undefined = links.data?.find((l) => l.link_type === "recurrence_of" && l.direction === "outgoing");

  async function reuse() {
    const overwrite = !!inc.resolution;
    if (overwrite && !(await ask({ title: "Replace the resolution steps?", body: "What is written here now is overwritten.", action: "Replace" }))) return;
    const r = await reuseFix(overwrite);
    setMsg(r.ok ? "Copied. Check the steps still fit this failure, then edit them." : r.message);
  }

  return (
    <div className="max-w-3xl space-y-10">
      {parent && (
        <section className="rounded-lg border border-line bg-surface p-6">
          <h2 className="mb-1 text-xl">Seen before as {parent.other.key}</h2>
          <p className="mb-4 text-sm text-muted">{parent.other.title}</p>
          {parent.other.root_cause || parent.other.resolution ? (
            <div className="space-y-4">
              {parent.other.root_cause && (
                <div>
                  <h3 className="mb-1 text-sm font-medium text-muted">Root cause then</h3>
                  <Markdown>{parent.other.root_cause}</Markdown>
                </div>
              )}
              {parent.other.resolution && (
                <div>
                  <h3 className="mb-1 text-sm font-medium text-muted">What fixed it</h3>
                  <Markdown>{parent.other.resolution}</Markdown>
                </div>
              )}
            </div>
          ) : (
            <p>That incident has no root cause or fix written yet.</p>
          )}
          {canWrite && parent.other.resolution && inc.status !== "resolved" && inc.status !== "closed" && (
            <div className="mt-5 flex items-center gap-4">
              <Button size="sm" onClick={reuse}>Reuse fix</Button>
              <p role="status" className="text-sm">{msg}</p>
            </div>
          )}
        </section>
      )}

      {editing ? (
        <EditCause inc={inc} patch={patch} onDone={() => setEditing(false)} />
      ) : (
        <section className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-xl">Root cause and fix</h2>
            {canWrite && <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>Edit root cause and fix</Button>}
          </div>
          {!inc.root_cause && !inc.resolution ? (
            <p className="text-muted">Nothing written yet. Resolving the incident needs both.</p>
          ) : (
            <>
              <dl className="grid gap-x-8 gap-y-2 text-sm md:grid-cols-[160px_1fr]">
                <dt className="text-muted">Cause category</dt>
                <dd>{inc.cause_category?.replaceAll("_", " ") ?? "Not set"}</dd>
                <dt className="text-muted">Fix type</dt>
                <dd>{inc.fix_type ? FIX_LABEL[inc.fix_type as keyof typeof FIX_LABEL] : "Not set"}{inc.is_workaround ? ", workaround" : ""}</dd>
                <dt className="text-muted">Resolved by</dt>
                <dd>{inc.resolved_by?.full_name ?? "Not yet"}</dd>
              </dl>
              {inc.failure_reason && <p className="text-lg">{inc.failure_reason}</p>}
              {inc.root_cause && <div><h3 className="mb-1 text-sm font-medium text-muted">Root cause</h3><Markdown>{inc.root_cause}</Markdown></div>}
              {inc.resolution && <div><h3 className="mb-1 text-sm font-medium text-muted">Resolution steps</h3><Markdown>{inc.resolution}</Markdown></div>}
            </>
          )}
        </section>
      )}
    </div>
  );
}

function EditCause({ inc, patch, onDone }: { inc: Incident; patch: (b: Record<string, unknown>) => Promise<Result>; onDone: () => void }) {
  const causes = useQuery({
    queryKey: ["causes"],
    queryFn: async () => (await api.GET("/api/v1/cause-categories")).data ?? [],
    staleTime: Infinity,
  });
  const [v, setV] = React.useState({
    cause_category_id: inc.cause_category_id?.toString() ?? "",
    failure_reason: inc.failure_reason ?? "",
    root_cause: inc.root_cause ?? "",
    resolution: inc.resolution ?? "",
    fix_type: inc.fix_type ?? "",
    is_workaround: inc.is_workaround,
  });
  const [res, setRes] = React.useState<Result | null>(null);
  const [busy, setBusy] = React.useState(false);
  const locked = inc.status === "resolved" || inc.status === "closed"; // required fields stay filled

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const r = await patch({
      cause_category_id: v.cause_category_id ? Number(v.cause_category_id) : null,
      failure_reason: v.failure_reason || null,
      root_cause: v.root_cause || null,
      resolution: v.resolution || null,
      fix_type: v.fix_type || null,
      is_workaround: v.is_workaround,
    });
    setBusy(false);
    setRes(r);
    if (r.ok) onDone();
  }

  return (
    <form onSubmit={save} className="grid gap-5">
      <h2 className="text-xl">Edit root cause and fix</h2>
      <Select label="Cause category" value={v.cause_category_id} onChange={(e) => setV({ ...v, cause_category_id: e.target.value })}>
        <option value="" disabled={locked}>Not set</option>
        {causes.data?.map((c) => (
          <option key={c.id} value={c.id}>{c.name.replaceAll("_", " ")}</option>
        ))}
      </Select>
      <Textarea label="Why it failed, in one line" rows={2} value={v.failure_reason} onChange={(e) => setV({ ...v, failure_reason: e.target.value })} />
      <Textarea label="Root cause" rows={5} value={v.root_cause} onChange={(e) => setV({ ...v, root_cause: e.target.value })} hint="Markdown works." />
      <Textarea label="Resolution steps" rows={6} value={v.resolution} onChange={(e) => setV({ ...v, resolution: e.target.value })} hint="Step by step, so someone else can repeat it." />
      <div className="grid gap-5 md:grid-cols-2">
        <Select label="Fix type" value={v.fix_type} onChange={(e) => setV({ ...v, fix_type: e.target.value })}>
          <option value="">Not set</option>
          {FIX_TYPES.map((f) => (
            <option key={f} value={f}>{FIX_LABEL[f]}</option>
          ))}
        </Select>
        <label className="flex items-center gap-2 self-end pb-3 text-sm">
          <input type="checkbox" checked={v.is_workaround} onChange={(e) => setV({ ...v, is_workaround: e.target.checked })} /> This is a workaround, not a fix
        </label>
      </div>
      <div className="flex items-center gap-4">
        <Button type="submit" disabled={busy}>Save root cause and fix</Button>
        <Button type="button" variant="secondary" onClick={onDone}>Cancel</Button>
        <p role="status" className="text-sm text-sev1">{busy ? "Saving…" : res && !res.ok ? res.message : ""}</p>
      </div>
    </form>
  );
}
