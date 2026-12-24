"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { Markdown } from "@/components/ui/markdown";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { Task } from "@/lib/api/types";
import { useBoardRealtime } from "@/lib/realtime";
import { hasRole } from "@/lib/roles";
import { PRIORITIES, PRIORITY_LABEL, TYPES, TYPE_LABEL } from "@/lib/tasks";
import { formatTime } from "@/lib/incidents";
import { cn } from "@/lib/utils";

type Problem = { detail?: string } | undefined;

function useTask(key: string) {
  return useQuery({
    queryKey: ["task", key],
    queryFn: async () => {
      const r = await api.GET("/api/v1/tasks/{key}", { params: { path: { key } } });
      if (r.response.status === 404) return null;
      if (!r.data) throw new Error("Could not load the task");
      return r.data;
    },
  });
}

function useActions(t: Task, setMsg: (m: string) => void) {
  const qc = useQueryClient();
  const done = (data: Task) => {
    qc.setQueryData(["task", t.key], data);
    for (const k of ["board", "tasks", "task-timeline"]) void qc.invalidateQueries({ queryKey: [k] });
  };
  const fail = (status: number, p: Problem) =>
    setMsg(status === 409 ? (p?.detail ?? "Someone changed this task. Reload and try again.") : status === 403 ? "Your role cannot do that." : (p?.detail ?? "Could not save."));
  return {
    async patch(body: Record<string, unknown>) {
      setMsg("");
      const r = await api.PATCH("/api/v1/tasks/{key}", { params: { path: { key: t.key }, header: { "if-match": `"${t.version}"` } }, body });
      if (r.data) { done(r.data); return true; }
      if (r.response.status === 409) void qc.invalidateQueries({ queryKey: ["task", t.key] });
      fail(r.response.status, r.error as Problem);
      return false;
    },
    async move(statusId: string) {
      setMsg("");
      const r = await api.POST("/api/v1/tasks/{key}/move", { params: { path: { key: t.key } }, body: { status_id: statusId } });
      if (r.data) done(r.data);
      else fail(r.response.status, r.error as Problem);
    },
    refresh: () => void qc.invalidateQueries({ queryKey: ["task", t.key] }),
  };
}

export function TaskDetail({ taskKey, modal }: { taskKey: string; modal?: boolean }) {
  const q = useTask(taskKey);
  if (q.isPending) return <p className="text-muted">Loading…</p>;
  if (q.isError) return <p className="text-sev1">Could not load the task. Reload to try again.</p>;
  if (!q.data) return <p>Task {taskKey} was not found.</p>;
  return <Loaded t={q.data} modal={modal} />;
}

function Loaded({ t, modal }: { t: Task; modal?: boolean }) {
  const ask = useConfirm();
  const me = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const [msg, setMsg] = React.useState("");
  const [editing, setEditing] = React.useState(false);
  const act = useActions(t, setMsg);
  const canWrite = hasRole(me.roles, "monitor");
  useBoardRealtime(t.board_id);

  const watching = t.watcher_ids.includes(me.id);
  const watch = useMutation({
    mutationFn: async () =>
      watching
        ? api.DELETE("/api/v1/tasks/{key}/watchers/me", { params: { path: { key: t.key } } })
        : api.PUT("/api/v1/tasks/{key}/watchers/me", { params: { path: { key: t.key } } }),
    onSuccess: act.refresh,
  });
  async function remove() {
    if (!(await ask({ title: `Delete ${t.key}?`, body: "It disappears from the board.", action: "Delete task" }))) return;
    const r = await api.DELETE("/api/v1/tasks/{key}", { params: { path: { key: t.key } } });
    if (r.response.ok) {
      void qc.invalidateQueries({ queryKey: ["board"] });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      router.back();
    } else setMsg("Only the reporter or a lead can delete a task.");
  }

  return (
    <article className="grid gap-10 lg:grid-cols-[1fr_300px]">
      <div className="min-w-0 space-y-10">
        <header>
          <p className="mb-2 flex flex-wrap items-center gap-3 text-sm text-muted">
            <span className="font-mono text-base text-ink">{t.key}</span>
            <span>{TYPE_LABEL[t.type]}</span>
            {t.parent && (
              <span>
                subtask of <Link className="link" href={`/tasks/${t.parent.key}`}>{t.parent.key}</Link>
              </span>
            )}
          </p>
          {editing ? (
            <EditText t={t} patch={act.patch} onDone={() => setEditing(false)} />
          ) : (
            <>
              <h1 className="mb-4 text-3xl">{t.title}</h1>
              {t.description ? <Markdown>{t.description}</Markdown> : <p className="text-muted">No description.</p>}
              {canWrite && (
                <Button className="mt-4" size="sm" variant="secondary" onClick={() => setEditing(true)}>
                  Edit title and description
                </Button>
              )}
            </>
          )}
        </header>
        <p role="status" className="text-sm text-sev1">{msg}</p>
        <Subtasks t={t} canWrite={canWrite} refresh={act.refresh} />
        <Incidents t={t} canWrite={canWrite} refresh={act.refresh} />
        <Links t={t} canWrite={canWrite} refresh={act.refresh} />
        <Activity t={t} canWrite={canWrite} />
      </div>

      <aside aria-label="Task fields" className="space-y-5 lg:border-l lg:border-line lg:pl-8">
        <Fields t={t} act={act} canWrite={canWrite} />
        <div className="flex flex-wrap gap-3 pt-2">
          <Button size="sm" variant="secondary" onClick={() => watch.mutate()} disabled={watch.isPending}>
            {watching ? "Stop watching" : "Watch task"}
          </Button>
          {canWrite && (t.reporter.id === me.id || hasRole(me.roles, "lead")) && (
            <Button size="sm" variant="secondary" onClick={remove}>Delete task</Button>
          )}
          {modal && (
            <Button size="sm" variant="secondary" asChild>
              <Link href={`/tasks/${t.key}`}>Open full page</Link>
            </Button>
          )}
        </div>
        <p className="text-sm text-muted">
          Reported by {t.reporter.full_name}, {formatTime(t.created_at, me.timezone)}
          {t.started_at && <><br />Started {formatTime(t.started_at, me.timezone)}</>}
          {t.completed_at && <><br />Finished {formatTime(t.completed_at, me.timezone)}</>}
        </p>
      </aside>
    </article>
  );
}

function EditText({ t, patch, onDone }: { t: Task; patch: (b: Record<string, unknown>) => Promise<boolean>; onDone: () => void }) {
  const [title, setTitle] = React.useState(t.title);
  const [desc, setDesc] = React.useState(t.description ?? "");
  const [busy, setBusy] = React.useState(false);
  return (
    <form
      className="grid gap-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        if (await patch({ title, description: desc || null })) onDone();
        setBusy(false);
      }}
    >
      <Field label="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
      <Textarea label="Description" rows={6} value={desc} onChange={(e) => setDesc(e.target.value)} hint="Markdown works." />
      <div className="flex gap-3">
        <Button type="submit" disabled={busy || !title.trim()}>Save changes</Button>
        <Button type="button" variant="secondary" onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}

function Fields({ t, act, canWrite }: { t: Task; act: ReturnType<typeof useActions>; canWrite: boolean }) {
  const statuses = useQuery({
    queryKey: ["board-statuses", t.board_key],
    queryFn: async () => (await api.GET("/api/v1/boards/{ref}/statuses", { params: { path: { ref: t.board_key } } })).data ?? [],
  });
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });
  const pipes = useQuery({
    queryKey: ["pipelines", "picker"],
    queryFn: async () => (await api.GET("/api/v1/pipelines", { params: { query: { limit: 200 } } })).data?.items ?? [],
  });
  const dis = !canWrite;
  return (
    <>
      <Select label="Status" disabled={dis} value={t.status.id} onChange={(e) => void act.move(e.target.value)}>
        {statuses.data?.map((s) => (
          <option key={s.id} value={s.id}>{s.name}</option>
        ))}
      </Select>
      <Select label="Assignee" disabled={dis} value={t.assignee?.id ?? ""} onChange={(e) => void act.patch({ assignee_id: e.target.value || null })}>
        <option value="">Unassigned</option>
        {users.data?.filter((u) => u.is_active).map((u) => (
          <option key={u.id} value={u.id}>{u.full_name}</option>
        ))}
      </Select>
      <Select label="Priority" disabled={dis} value={t.priority} onChange={(e) => void act.patch({ priority: e.target.value })}>
        {PRIORITIES.map((p) => (
          <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>
        ))}
      </Select>
      <Select label="Type" disabled={dis} value={t.type} onChange={(e) => void act.patch({ type: e.target.value })}>
        {TYPES.map((x) => (
          <option key={x} value={x}>{TYPE_LABEL[x]}</option>
        ))}
      </Select>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="due" className="text-sm font-medium">
          Due date {t.overdue && <span className="font-medium text-sev1">(overdue)</span>}
        </label>
        <input id="due" type="date" disabled={dis} value={t.due_date ?? ""} onChange={(e) => void act.patch({ due_date: e.target.value || null })}
          className={cn("h-12 rounded-sm border bg-bg px-3 hover:border-ink", t.overdue ? "border-sev1" : "border-ink/30")} />
      </div>
      <Select label="Pipeline" disabled={dis} value={t.pipeline?.id ?? ""} onChange={(e) => void act.patch({ pipeline_id: e.target.value || null })}>
        <option value="">None</option>
        {pipes.data?.map((p) => (
          <option key={p.id} value={p.id}>{p.name}</option>
        ))}
      </Select>
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-xl">{title}</h2>
      {children}
    </section>
  );
}

function Subtasks({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const qc = useQueryClient();
  const [title, setTitle] = React.useState("");
  const [msg, setMsg] = React.useState("");
  if (t.parent) return null; // subtasks cannot have subtasks
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/tasks", { body: { title: title.trim(), parent_key: t.key, board: t.board_key } });
    if (r.data) {
      setTitle("");
      setMsg("");
      refresh();
      void qc.invalidateQueries({ queryKey: ["board"] });
    } else setMsg("Could not add the subtask.");
  }
  return (
    <Section title="Subtasks">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.subtasks.map((s) => (
          <li key={s.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Link href={`/tasks/${s.key}`} className="link font-mono">{s.key}</Link>
            <span className="min-w-0 flex-1 truncate">{s.title}</span>
            <span className="text-muted">{s.status.name}</span>
          </li>
        ))}
        {t.subtasks.length === 0 && <li className="py-3 text-muted">No subtasks.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Field label="New subtask" value={title} onChange={(e) => setTitle(e.target.value)} className="w-72" />
          <Button type="submit" size="sm" disabled={!title.trim()}>Add subtask</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}

function Incidents({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const ask = useConfirm();
  const [key, setKey] = React.useState("");
  const [msg, setMsg] = React.useState("");
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/tasks/{key}/incidents", { params: { path: { key: t.key } }, body: { incident_key: key.trim() } });
    if (r.data) { setKey(""); setMsg(""); refresh(); }
    else setMsg(((r.error as Problem)?.detail) ?? "Could not link the incident.");
  }
  async function remove(ik: string) {
    if (!(await ask({ title: `Unlink ${ik}?`, action: "Unlink" }))) return;
    await api.DELETE("/api/v1/tasks/{key}/incidents/{incident_key}", { params: { path: { key: t.key, incident_key: ik } } });
    refresh();
  }
  return (
    <Section title="Linked incidents">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.incidents.map((i) => (
          <li key={i.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Link href={`/incidents/${i.key}`} className="link font-mono">{i.key}</Link>
            <span className="min-w-0 flex-1 truncate">{i.title}</span>
            <SeverityBadge severity={i.severity as "sev1"} />
            <StatusPill status={i.status as "open"} />
            {canWrite && <button type="button" className="text-muted underline hover:text-ink" onClick={() => remove(i.key)}>Unlink</button>}
          </li>
        ))}
        {t.incidents.length === 0 && <li className="py-3 text-muted">Not linked to an incident.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Field label="Incident key, e.g. INC-1002" value={key} onChange={(e) => setKey(e.target.value)} className="w-56" />
          <Button type="submit" size="sm" disabled={!key.trim()}>Link incident</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}

const LINK_LABEL = { blocks: "Blocks", is_blocked_by: "Is blocked by", relates_to: "Relates to", duplicates: "Duplicates" } as const;

function Links({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const ask = useConfirm();
  const [to, setTo] = React.useState("");
  const [type, setType] = React.useState<keyof typeof LINK_LABEL>("blocks");
  const [msg, setMsg] = React.useState("");
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/tasks/{key}/links", { params: { path: { key: t.key } }, body: { to_key: to.trim(), link_type: type } });
    if (r.data) { setTo(""); setMsg(""); refresh(); }
    else setMsg(((r.error as Problem)?.detail) ?? "Could not link the tasks.");
  }
  async function remove(id: string) {
    if (!(await ask({ title: "Remove this task link?", action: "Remove" }))) return;
    await api.DELETE("/api/v1/tasks/{key}/links/{link_id}", { params: { path: { key: t.key, link_id: id } } });
    refresh();
  }
  return (
    <Section title="Linked tasks">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.links.map((l) => (
          <li key={l.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <span className="w-28 text-muted">{LINK_LABEL[l.link_type]}</span>
            <Link href={`/tasks/${l.other.key}`} className="link font-mono">{l.other.key}</Link>
            <span className="min-w-0 flex-1 truncate">{l.other.title}</span>
            <span className="text-muted">{l.other.status.name}</span>
            {canWrite && <button type="button" className="text-muted underline hover:text-ink" onClick={() => remove(l.id)}>Remove</button>}
          </li>
        ))}
        {t.links.length === 0 && <li className="py-3 text-muted">No linked tasks.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Select label="This task" value={type} onChange={(e) => setType(e.target.value as keyof typeof LINK_LABEL)}>
            {Object.entries(LINK_LABEL).map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </Select>
          <Field label="Task key, e.g. DM-12" value={to} onChange={(e) => setTo(e.target.value)} className="w-44" />
          <Button type="submit" size="sm" disabled={!to.trim()}>Link task</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}

function Activity({ t, canWrite }: { t: Task; canWrite: boolean }) {
  const ask = useConfirm();
  const me = useMe();
  const qc = useQueryClient();
  const [body, setBody] = React.useState("");
  const events = useQuery({
    queryKey: ["task-timeline", t.key],
    queryFn: async () => (await api.GET("/api/v1/tasks/{key}/timeline", { params: { path: { key: t.key } } })).data ?? [],
  });
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });
  const name = (id: unknown) => users.data?.find((u) => u.id === id)?.full_name ?? "someone";
  const refresh = () => void qc.invalidateQueries({ queryKey: ["task-timeline", t.key] });
  const add = useMutation({
    mutationFn: async () => api.POST("/api/v1/tasks/{key}/comments", { params: { path: { key: t.key } }, body: { body } }),
    onSuccess: () => { setBody(""); refresh(); },
  });
  const del = useMutation({
    mutationFn: async (id: string) => api.DELETE("/api/v1/tasks/{key}/comments/{comment_id}", { params: { path: { key: t.key, comment_id: id } } }),
    onSuccess: refresh,
  });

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
                    <button type="button" className="mt-2 text-sm text-muted underline hover:text-ink" onClick={async () => (await ask({ title: "Delete this comment?", action: "Delete" })) && del.mutate(String((e.data as { comment_id?: string }).comment_id))}>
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
        <form onSubmit={(e) => { e.preventDefault(); if (body.trim()) add.mutate(); }} className="grid gap-3">
          <Textarea label="Add a comment" rows={3} value={body} onChange={(e) => setBody(e.target.value)} hint="Markdown works." />
          <div><Button type="submit" disabled={add.isPending || !body.trim()}>Add comment</Button></div>
        </form>
      )}
    </Section>
  );
}
