"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Markdown } from "@/components/ui/markdown";
import type { Task } from "@/lib/api/types";
import { formatTime } from "@/lib/incidents";
import { useBoardRealtime } from "@/lib/realtime";
import { hasRole } from "@/lib/roles";
import { TYPE_LABEL } from "@/lib/tasks";

import { useTask, useTaskActions, useTaskWriters, useWatchTask } from "../../hooks";
import { Activity } from "./activity";
import { EditText } from "./edit-text";
import { Fields } from "./fields";
import { Incidents } from "./incidents";
import { Links } from "./links";
import { Subtasks } from "./subtasks";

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
  const writers = useTaskWriters();
  const [msg, setMsg] = React.useState("");
  const [editing, setEditing] = React.useState(false);
  const act = useTaskActions(t, setMsg);
  const canWrite = hasRole(me.roles, "monitor");
  useBoardRealtime(t.board_id);

  const watching = t.watcher_ids.includes(me.id);
  const watch = useWatchTask(t.key, watching);
  async function remove() {
    if (!(await ask({ title: `Delete ${t.key}?`, body: "It disappears from the board.", action: "Delete task" }))) return;
    const r = await writers.remove(t.key);
    if (r.response.ok) router.back();
    else setMsg("Only the reporter or a lead can delete a task.");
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
