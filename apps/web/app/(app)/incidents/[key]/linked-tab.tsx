"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import type { Incident } from "@/lib/api/types";
import { PRIORITY_LABEL } from "@/lib/tasks";
import { hasRole } from "@/lib/roles";

import type { Problem } from "./use-incident";

const TYPES = [
  ["recurrence_of", "Is a recurrence of"],
  ["duplicate_of", "Is a duplicate of"],
  ["related_to", "Is related to"],
  ["caused_by", "Was caused by"],
] as const;
const label = (t: string, dir: string) =>
  dir === "outgoing"
    ? (TYPES.find((x) => x[0] === t)?.[1] ?? t)
    : { recurrence_of: "Has recurrence", duplicate_of: "Has duplicate", related_to: "Is related to", caused_by: "Caused" }[t] ?? t;

export function LinkedTab({ inc }: { inc: Incident }) {
  const ask = useConfirm();
  const me = useMe();
  const qc = useQueryClient();
  const canWrite = hasRole(me.roles, "monitor");
  const [to, setTo] = React.useState("");
  const [type, setType] = React.useState<(typeof TYPES)[number][0]>("recurrence_of");
  const [msg, setMsg] = React.useState("");

  const links = useQuery({
    queryKey: ["incident-links", inc.key],
    queryFn: async () => (await api.GET("/api/v1/incidents/{key}/links", { params: { path: { key: inc.key } } })).data ?? [],
  });
  const family = useQuery({
    queryKey: ["incident-family", inc.key, inc.recurrence_count],
    queryFn: async () => (await api.GET("/api/v1/incidents/{key}/family", { params: { path: { key: inc.key } } })).data,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["incident", inc.key] });
    void qc.invalidateQueries({ queryKey: ["incident-links", inc.key] });
    void qc.invalidateQueries({ queryKey: ["incident-family", inc.key] });
    void qc.invalidateQueries({ queryKey: ["incident-timeline", inc.key] });
    void qc.invalidateQueries({ queryKey: ["incidents"] });
  };
  const add = useMutation({
    mutationFn: async () => api.POST("/api/v1/incidents/{key}/links", { params: { path: { key: inc.key } }, body: { to_key: to.trim(), link_type: type } }),
    onSuccess: (r) => {
      if (r.response.ok) {
        setTo("");
        setMsg("");
        refresh();
      } else setMsg(((r.error as Problem)?.detail ?? "Could not link.") + "");
    },
  });
  const del = useMutation({
    mutationFn: async (id: string) => api.DELETE("/api/v1/incidents/{key}/links/{link_id}", { params: { path: { key: inc.key, link_id: id } } }),
    onSuccess: refresh,
  });

  const tasks = useQuery({
    queryKey: ["incident-tasks", inc.key],
    queryFn: async () => (await api.GET("/api/v1/incidents/{key}/tasks", { params: { path: { key: inc.key } } })).data ?? [],
  });
  const [fu, setFu] = React.useState("");
  const [fuMsg, setFuMsg] = React.useState("");
  const followUp = useMutation({
    mutationFn: async () => api.POST("/api/v1/incidents/{key}/follow-up-task", { params: { path: { key: inc.key } }, body: { title: fu.trim() || null } }),
    onSuccess: (r) => {
      if (r.response.ok) {
        setFu("");
        setFuMsg("");
        void qc.invalidateQueries({ queryKey: ["incident-tasks", inc.key] });
        void qc.invalidateQueries({ queryKey: ["board"] });
      } else setFuMsg("Could not create the follow-up task.");
    },
  });

  return (
    <div className="max-w-3xl space-y-10">
      <section>
        <h2 className="mb-3 text-xl">Follow-up tasks</h2>
        <ul className="mb-4 divide-y divide-line border-y border-line">
          {tasks.data?.map((t) => (
            <li key={t.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
              <Link href={`/tasks/${t.key}`} className="link font-mono">{t.key}</Link>
              <span className="min-w-0 flex-1 truncate">{t.title}</span>
              <span className="text-muted">{t.status.name}</span>
              <span className="text-muted">{PRIORITY_LABEL[t.priority]}</span>
            </li>
          ))}
          {tasks.data?.length === 0 && <li className="py-3 text-muted">No tasks linked to this incident.</li>}
        </ul>
        {canWrite && (
          <form onSubmit={(e) => { e.preventDefault(); followUp.mutate(); }} className="flex flex-wrap items-end gap-3">
            <Field label="Follow-up title (optional)" value={fu} onChange={(e) => setFu(e.target.value)} className="w-96" />
            <Button type="submit" size="sm" disabled={followUp.isPending}>Create follow-up task</Button>
            <p role="status" className="text-sm text-sev1">{fuMsg}</p>
          </form>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-xl">Recurrence family</h2>
        {family.data && family.data.count > 1 ? (
          <>
            <p className="mb-3 text-sm text-muted">{family.data.count} incidents in this family. The first one is {family.data.root.key}.</p>
            <ul className="divide-y divide-line border-y border-line">
              {family.data.members.map((m) => (
                <li key={m.key} className="flex flex-wrap items-center gap-3 py-3">
                  <Link href={`/incidents/${m.key}`} className="link font-mono">{m.key}</Link>
                  <span className="min-w-0 flex-1 truncate">{m.title}</span>
                  <SeverityBadge severity={m.severity} />
                  <StatusPill status={m.status} />
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-muted">No earlier or later recurrences linked.</p>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-xl">Links</h2>
        <ul className="divide-y divide-line border-y border-line">
          {links.data?.map((l) => (
            <li key={l.id} className="flex flex-wrap items-center gap-3 py-3">
              <span className="w-44 text-sm text-muted">{label(l.link_type, l.direction)}</span>
              <Link href={`/incidents/${l.other.key}`} className="link font-mono">{l.other.key}</Link>
              <span className="min-w-0 flex-1 truncate">{l.other.title}</span>
              {l.similarity_score != null && <span className="text-sm text-muted">{Math.round(l.similarity_score * 100)}% match</span>}
              {canWrite && (
                <button type="button" className="text-sm text-muted underline hover:text-ink" onClick={async () => (await ask({ title: "Remove this link?", action: "Remove" })) && del.mutate(l.id)}>
                  Remove
                </button>
              )}
            </li>
          ))}
          {links.data?.length === 0 && <li className="py-3 text-muted">No links yet.</li>}
        </ul>
      </section>

      {canWrite && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (to.trim()) add.mutate();
          }}
          className="grid max-w-xl gap-4"
        >
          <h2 className="text-xl">Link another incident</h2>
          <Select label="This incident" value={type} onChange={(e) => setType(e.target.value as typeof type)}>
            {TYPES.map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </Select>
          <Field label="Earlier incident key, e.g. INC-1002" value={to} onChange={(e) => setTo(e.target.value)} />
          <div className="flex items-center gap-4">
            <Button type="submit" disabled={add.isPending || !to.trim()}>Link incident</Button>
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </form>
      )}
    </div>
  );
}
