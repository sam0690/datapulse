"use client";

import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Markdown } from "@/components/ui/markdown";
import { Textarea } from "@/components/ui/textarea";
import { useUsers } from "@/features/users/hooks";
import type { Task } from "@/lib/api/types";
import { formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

import { useTaskComments, useTaskTimeline } from "../../hooks";
import { Section } from "./section";

export function Activity({ t, canWrite }: { t: Task; canWrite: boolean }) {
  const ask = useConfirm();
  const me = useMe();
  const [body, setBody] = React.useState("");
  const events = useTaskTimeline(t.key);
  const users = useUsers();
  const name = (id: unknown) => users.data?.find((u) => u.id === id)?.full_name ?? "someone";
  const comments = useTaskComments(t.key);
  const add = () => comments.add.mutate(body, { onSuccess: () => setBody("") });

  const text = (e: NonNullable<typeof events.data>[number]): React.ReactNode => {
    const d = e.data as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
    switch (e.event_type) {
      case "created": return <>created this task in <b>{d.status}</b></>;
      case "status_changed": return <>moved it from <b>{d.from}</b> to <b>{d.to}</b></>;
      case "assigned": return d.to ? <>assigned it to <b>{name(d.to)}</b></> : <>unassigned it</>;
      case "field_updated": return <>changed {Object.keys(d.fields ?? {}).map((k) => k.replaceAll("_", " ")).join(", ")}</>;
      case "linked": return <>linked it ({String(d.link_type).replaceAll("_", " ")}) {d.other}</>;
      case "linked_from": return <>{d.from} was linked ({String(d.link_type).replaceAll("_", " ")}) to this task</>;
      case "unlinked": return <>removed a link</>;
      case "incident_linked": return <>linked incident {d.incident}</>;
      case "incident_unlinked": return <>unlinked incident {d.incident}</>;
      default: return e.event_type.replaceAll("_", " ");
    }
  };

  return (
    <Section title="Activity">
      <ol className="mb-8 space-y-4">
        {events.data?.map((e) => (
          <li key={e.id} className="grid grid-cols-[110px_1fr] gap-4 text-sm">
            <time dateTime={e.created_at} className="pt-0.5 text-muted">{formatTime(e.created_at, me.timezone)}</time>
            <div>
              <p><b>{e.actor?.full_name ?? "System"}</b> {e.event_type === "commented" ? "commented" : text(e)}</p>
              {e.event_type === "commented" && (
                <div className="mt-2 rounded-sm border border-line p-3 text-base">
                  <Markdown>{String((e.data as { body?: string }).body ?? "")}</Markdown>
                  {(e.actor?.id === me.id || hasRole(me.roles, "lead")) && (
                    <button type="button" className="mt-2 text-sm text-muted underline hover:text-ink" onClick={async () => (await ask({ title: "Delete this comment?", action: "Delete" })) && comments.remove.mutate(String((e.data as { comment_id?: string }).comment_id))}>
                      Delete comment
                    </button>
                  )}
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
      {canWrite && (
        <form onSubmit={(e) => { e.preventDefault(); if (body.trim()) add(); }} className="grid gap-3">
          <Textarea label="Add a comment" rows={3} value={body} onChange={(e) => setBody(e.target.value)} hint="Markdown works." />
          <div><Button type="submit" disabled={comments.add.isPending || !body.trim()}>Add comment</Button></div>
        </form>
      )}
    </Section>
  );
}
