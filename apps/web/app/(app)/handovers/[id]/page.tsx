"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { HandoverStatus } from "@/components/handovers/status";
import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { Handover, HandoverItem } from "@/lib/api/types";
import { hasRole } from "@/lib/roles";
import { dayKey, dayLabel, hm } from "@/lib/shifts";
import { cn } from "@/lib/utils";


type Edit = { summary: string; risks: string; items: Record<string, { note: string; reassign: boolean }> };
const draftOf = (h: Handover): Edit => ({
  summary: h.summary ?? "",
  risks: h.risks ?? "",
  items: Object.fromEntries(h.items.map((i) => [i.id, { note: i.note ?? "", reassign: i.reassign }])),
});

/* One screen for all three people: the author edits, the recipient reviews and accepts, anyone reads. */
export default function HandoverPage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const qc = useQueryClient();
  const { data: h } = useQuery({
    queryKey: ["handover", id],
    queryFn: async () => (await api.GET("/api/v1/handovers/{hid}", { params: { path: { hid: id } } })).data ?? null,
  });
  const [edit, setEdit] = React.useState<Edit | null>(null);
  const [accept, setAccept] = React.useState<Set<string> | null>(null);
  const [reply, setReply] = React.useState("");
  const [msg, setMsg] = React.useState("");
  const loaded = React.useRef("");

  React.useEffect(() => {
    if (h && loaded.current !== `${h.id}:${h.version}`) {
      loaded.current = `${h.id}:${h.version}`;
      setEdit(draftOf(h));
      setAccept(new Set(h.items.filter((i) => i.reassign).map((i) => i.id)));
    }
  }, [h]);

  if (!h || !edit || !accept) return <p className="text-muted">Loading…</p>;

  const lead = hasRole(me.roles, "lead");
  const canEdit = (me.id === h.from_user.id || lead) && (h.status === "draft" || h.status === "clarification_requested");
  const canReview = (me.id === h.to_user?.id || lead) && h.status === "submitted";
  const canTalk = (me.id === h.from_user.id || me.id === h.to_user?.id || lead) && h.status !== "acknowledged";
  const set = (data: Handover) => qc.setQueryData(["handover", id], data);
  const done = async (r: { data?: Handover; error?: unknown }, fail: string) => {
    if (r.data) {
      setMsg("");
      set(r.data);
      await qc.invalidateQueries({ queryKey: ["handovers"] });
    } else setMsg(((r.error as { detail?: string })?.detail) ?? fail);
    return !!r.data;
  };

  const save = () =>
    api.PUT("/api/v1/handovers/{hid}", {
      params: { path: { hid: id }, header: { "if-match": `"${h.version}"` } },
      body: {
        summary: edit.summary,
        risks: edit.risks,
        items: h.items.map((i) => ({ id: i.id, note: edit.items[i.id].note || null, reassign: edit.items[i.id].reassign })),
      },
    });
  const submit = async () => {
    const saved = await save();
    if (!(await done(saved, "Could not save."))) return;
    await done(await api.POST("/api/v1/handovers/{hid}/submit", { params: { path: { hid: id } } }), "Could not submit.");
  };

  const groups: [string, HandoverItem[]][] = [
    ["Open incidents", h.items.filter((i) => i.incident_id && !i.snapshot.resolved_in_shift)],
    ["Tasks in progress or blocked", h.items.filter((i) => i.task_id)],
    ["Resolved during the shift", h.items.filter((i) => i.incident_id && i.snapshot.resolved_in_shift)],
  ];

  return (
    <>
      <div className="mb-8 flex flex-wrap items-center gap-4">
        <h1 className="font-mono text-3xl">{h.key}</h1>
        <HandoverStatus status={h.status} />
        <p className="text-muted">
          {h.from_user.full_name} → {h.to_user?.full_name ?? "next primary (set on submit)"} · {h.from_shift.name} {dayLabel(dayKey(h.from_shift.starts_at, "Asia/Kathmandu"))}, {hm(h.from_shift.starts_at, "Asia/Kathmandu")}–{hm(h.from_shift.ends_at, "Asia/Kathmandu")}
        </p>
        <Link href="/handovers" className="link ml-auto text-sm">All handovers</Link>
      </div>

      <div className="grid gap-12 lg:grid-cols-[1fr_360px]">
        <div className="grid gap-10">
          <section aria-labelledby="notes" className="grid gap-4">
            <h2 id="notes" className="text-2xl">Notes</h2>
            {canEdit ? (
              <>
                <Textarea label="Summary" rows={4} value={edit.summary} onChange={(e) => setEdit({ ...edit, summary: e.target.value })} />
                <Textarea label="Risks and things to watch" rows={4} value={edit.risks} onChange={(e) => setEdit({ ...edit, risks: e.target.value })} />
              </>
            ) : (
              <dl className="grid gap-4 text-sm">
                <div><dt className="font-medium">Summary</dt><dd className="whitespace-pre-wrap">{h.summary || <span className="text-muted">None</span>}</dd></div>
                <div><dt className="font-medium">Risks and things to watch</dt><dd className="whitespace-pre-wrap">{h.risks || <span className="text-muted">None</span>}</dd></div>
              </dl>
            )}
          </section>

          <section aria-labelledby="health">
            <h2 id="health" className="mb-3 text-2xl">Pipeline health, last 24 hours</h2>
            <ul className="divide-y divide-line border-y border-line text-sm">
              {h.pipeline_health.map((p) => (
                <li key={String(p.pipeline_id)} className="flex gap-3 py-2">
                  <Link href={`/pipelines/${p.pipeline_id}`} className="link flex-1">{String(p.name)}</Link>
                  <span className="text-muted">{String(p.health)}</span>
                  <span>{String(p.incidents_24h)} incidents, {String(p.open)} open</span>
                </li>
              ))}
              {h.pipeline_health.length === 0 && <li className="py-3 text-muted">No incidents in the last 24 hours.</li>}
            </ul>
          </section>

          {groups.map(([title, items]) => (
            <section key={title} aria-label={title}>
              <h2 className="mb-3 text-2xl">{title}</h2>
              <ul className="divide-y divide-line border-y border-line">
                {items.map((i) => {
                  const e = edit.items[i.id];
                  const key = String(i.snapshot.key);
                  return (
                    <li key={i.id} className="grid gap-2 py-3 text-sm" data-testid={`item-${key}`}>
                      <div className="flex flex-wrap items-center gap-3">
                        <Link href={i.incident_id ? `/incidents/${key}` : `/tasks/${key}`} className="link font-mono">{key}</Link>
                        <span className="min-w-0 flex-1">{String(i.snapshot.title)}</span>
                        <span className="text-muted">{String(i.snapshot.status)}</span>
                        {canEdit && i.reassign !== undefined && !i.snapshot.resolved_in_shift && (
                          <label className="flex items-center gap-2">
                            <input type="checkbox" className="size-4" checked={e.reassign} onChange={(ev) => setEdit({ ...edit, items: { ...edit.items, [i.id]: { ...e, reassign: ev.target.checked } } })} />
                            Hand over
                          </label>
                        )}
                        {canReview && i.reassign && (
                          <label className="flex items-center gap-2">
                            <input type="checkbox" className="size-4" checked={accept.has(i.id)} onChange={(ev) => { const n = new Set(accept); if (ev.target.checked) n.add(i.id); else n.delete(i.id); setAccept(n); }} />
                            Take over
                          </label>
                        )}
                        {h.status === "acknowledged" && i.reassign && (
                          <span className={cn("font-medium", i.state === "accepted" ? "text-ok" : "text-muted")}>{i.state === "accepted" ? "Accepted" : "Declined"}</span>
                        )}
                      </div>
                      {canEdit ? (
                        <input aria-label={`Note for ${key}`} placeholder="Note for the next person" value={e.note} onChange={(ev) => setEdit({ ...edit, items: { ...edit.items, [i.id]: { ...e, note: ev.target.value } } })} className="h-10 rounded-sm border border-ink/30 bg-bg px-3 hover:border-ink" />
                      ) : (
                        i.note && <p className="text-muted">{i.note}</p>
                      )}
                    </li>
                  );
                })}
                {items.length === 0 && <li className="py-3 text-muted">None.</li>}
              </ul>
            </section>
          ))}

          <div className="flex flex-wrap items-center gap-3">
            {canEdit && (
              <>
                <Button onClick={submit}>{h.status === "draft" ? "Submit handover" : "Resubmit handover"}</Button>
                <Button variant="secondary" onClick={async () => done(await save(), "Could not save.")}>Save draft</Button>
              </>
            )}
            {canReview && (
              <Button onClick={async () => done(await api.POST("/api/v1/handovers/{hid}/acknowledge", { params: { path: { hid: id } }, body: { accepted_item_ids: [...accept] } }), "Could not accept.")}>
                Accept and take over {accept.size} {accept.size === 1 ? "item" : "items"}
              </Button>
            )}
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </div>

        <aside aria-labelledby="thread" className="grid content-start gap-4">
          <h2 id="thread" className="text-2xl">Conversation</h2>
          <ul className="grid gap-3 text-sm">
            {h.comments.map((c) => (
              <li key={c.id} className="border-l-2 border-line pl-3">
                <p className="font-medium">{c.author.full_name} <span className="font-normal text-muted">{new Date(c.created_at).toLocaleString()}</span></p>
                <p className="whitespace-pre-wrap">{c.body}</p>
              </li>
            ))}
            {h.comments.length === 0 && <li className="text-muted">No messages.</li>}
          </ul>
          {canTalk && (
            <div className="grid gap-3">
              <Textarea label={canReview ? "Question or reply" : "Reply"} rows={3} value={reply} onChange={(e) => setReply(e.target.value)} />
              <div className="flex flex-wrap gap-3">
                {canReview && (
                  <Button variant="secondary" disabled={!reply.trim()} onClick={async () => { if (await done(await api.POST("/api/v1/handovers/{hid}/request-clarification", { params: { path: { hid: id } }, body: { comment: reply } }), "Could not send.")) setReply(""); }}>
                    Request clarification
                  </Button>
                )}
                {!canReview && (
                  <Button variant="secondary" disabled={!reply.trim()} onClick={async () => { if (await done(await api.POST("/api/v1/handovers/{hid}/comments", { params: { path: { hid: id } }, body: { body: reply } }), "Could not send.")) setReply(""); }}>
                    Send reply
                  </Button>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </>
  );
}
