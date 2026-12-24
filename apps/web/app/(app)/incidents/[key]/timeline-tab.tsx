"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Markdown } from "@/components/ui/markdown";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { Incident, TimelineEvent } from "@/lib/api/types";
import { STATUS_LABEL, formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

type D = Record<string, unknown>;
const FIELD_NAME: Record<string, string> = {
  assignee_id: "assignee", cause_category_id: "cause category", error_message: "error message",
  root_cause: "root cause", failure_reason: "failure reason", fix_type: "fix type",
  is_workaround: "workaround", resolved_by_id: "resolved by", affected_assets: "affected tables",
};
const short = (v: unknown) => (v === null || v === undefined || v === "" ? "empty" : typeof v === "string" ? (v.length > 60 ? v.slice(0, 60) + "…" : v) : JSON.stringify(v));

function describe(e: TimelineEvent, userName: (id: unknown) => string): React.ReactNode {
  const d = e.data as D;
  switch (e.event_type) {
    case "created":
      return <>logged this incident ({String(d.severity)}) on {String(d.pipeline)}</>;
    case "status_changed":
      return (
        <>
          moved it from <b>{STATUS_LABEL[d.from as keyof typeof STATUS_LABEL]}</b> to <b>{STATUS_LABEL[d.to as keyof typeof STATUS_LABEL]}</b>
          {d.note ? <span className="text-muted">: {String(d.note)}</span> : null}
        </>
      );
    case "field_updated": {
      const f = d.fields as Record<string, { from: unknown; to: unknown }>;
      return (
        <>
          changed{" "}
          {Object.entries(f).map(([k, x], i) => (
            <span key={k}>
              {i > 0 && "; "}
              {FIELD_NAME[k] ?? k.replaceAll("_", " ")} from <i>{k.endsWith("_id") ? userName(x.from) : short(x.from)}</i> to <i>{k.endsWith("_id") ? userName(x.to) : short(x.to)}</i>
            </span>
          ))}
        </>
      );
    }
    case "assigned":
      return d.to ? <>assigned it to <b>{userName(d.to)}</b></> : <>unassigned it</>;
    case "linked":
      return <>linked it as {String(d.link_type).replaceAll("_", " ")} {String(d.to)}</>;
    case "linked_from":
      return <>{String(d.from)} was linked as {String(d.link_type).replaceAll("_", " ")} this incident</>;
    case "unlinked":
      return <>removed a {String(d.link_type).replaceAll("_", " ")} link</>;
    case "fix_reused":
      return <>reused the fix from {String(d.from)}</>;
    case "attachment_added":
      return <>attached {String(d.filename)}</>;
    case "attachment_removed":
      return <>removed {String(d.filename)}</>;
    default:
      return e.event_type.replaceAll("_", " ");
  }
}

export function TimelineTab({ inc }: { inc: Incident }) {
  const ask = useConfirm();
  const me = useMe();
  const qc = useQueryClient();
  const [body, setBody] = React.useState("");
  const [msg, setMsg] = React.useState("");
  const canWrite = hasRole(me.roles, "monitor");

  const users = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [],
  });
  const userName = (id: unknown) => users.data?.find((u) => u.id === id)?.full_name ?? "someone";
  const events = useQuery({
    queryKey: ["incident-timeline", inc.key],
    queryFn: async () => (await api.GET("/api/v1/incidents/{key}/timeline", { params: { path: { key: inc.key } } })).data ?? [],
  });

  const add = useMutation({
    mutationFn: async () => api.POST("/api/v1/incidents/{key}/comments", { params: { path: { key: inc.key } }, body: { body } }),
    onSuccess: (r) => {
      if (r.response.ok) {
        setBody("");
        setMsg("");
        void qc.invalidateQueries({ queryKey: ["incident-timeline", inc.key] });
      } else setMsg("Could not add the comment.");
    },
  });
  const del = useMutation({
    mutationFn: async (id: string) =>
      api.DELETE("/api/v1/incidents/{key}/comments/{comment_id}", { params: { path: { key: inc.key, comment_id: id } } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["incident-timeline", inc.key] }),
  });

  return (
    <div className="max-w-3xl">
      <ol className="mb-10 space-y-5">
        {events.data?.map((e) => (
          <li key={e.id} className="grid grid-cols-[110px_1fr] gap-4 text-sm">
            <time dateTime={e.created_at} className="pt-0.5 text-muted">{formatTime(e.created_at, me.timezone)}</time>
            <div>
              <p>
                <b>{e.actor?.full_name ?? "System"}</b>{" "}
                {e.event_type === "commented" ? "commented" : describe(e, userName)}
              </p>
              {e.event_type === "commented" && (
                <div className="mt-2 rounded-sm border border-line p-3 text-base">
                  <Markdown>{String((e.data as D).body ?? "")}</Markdown>
                  {(e.actor?.id === me.id || hasRole(me.roles, "lead")) && (
                    <button
                      type="button"
                      className="mt-2 text-sm text-muted underline hover:text-ink"
                      onClick={async () => (await ask({ title: "Delete this comment?", action: "Delete" })) && del.mutate(String((e.data as D).comment_id))}
                    >
                      Delete comment
                    </button>
                  )}
                </div>
              )}
            </div>
          </li>
        ))}
        {events.isPending && <li className="text-muted">Loading…</li>}
      </ol>
      {canWrite && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (body.trim()) add.mutate();
          }}
          className="grid gap-3"
        >
          <Textarea label="Add a comment" rows={3} value={body} onChange={(e) => setBody(e.target.value)} hint="Markdown works." />
          <div className="flex items-center gap-4">
            <Button type="submit" disabled={add.isPending || !body.trim()}>Add comment</Button>
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </form>
      )}
    </div>
  );
}
