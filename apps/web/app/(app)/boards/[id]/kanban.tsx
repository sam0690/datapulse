"use client";

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCorners,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { CardBody, GripIcon } from "@/components/tasks/card";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { BoardView, TaskCard } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type Cols = Record<string, TaskCard[]>;
const toCols = (v: BoardView): Cols => Object.fromEntries(v.columns.map((c) => [c.status.id, c.tasks]));

function SortableCard({ t, dimmed }: { t: TaskCard; dimmed: boolean }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: t.key });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("list-none touch-manipulation", isDragging && "opacity-30")}
      {...listeners}
    >
      <CardBody
        t={t}
        dimmed={dimmed}
        handle={
          <button type="button" aria-label={`Move ${t.key}. Press space, then arrow keys.`} className="rounded-sm p-0.5 hover:bg-surface" {...attributes}>
            <GripIcon />
          </button>
        }
      />
    </li>
  );
}

function QuickAdd({ statusId, onAdded }: { statusId: string; onAdded: () => void }) {
  const [open, setOpen] = React.useState(false);
  const [title, setTitle] = React.useState("");
  const [msg, setMsg] = React.useState("");
  const [assignee, setAssignee] = React.useState("");
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });
  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    const r = await api.POST("/api/v1/tasks", { body: { title: title.trim(), status_id: statusId, assignee_id: assignee || null } });
    if (r.data) {
      setTitle("");
      setAssignee("");
      setMsg("");
      onAdded();
    } else setMsg(r.response.status === 409 ? "This column is full." : "Could not add the task.");
  }
  if (!open)
    return (
      <Button size="sm" variant="secondary" className="w-full" onClick={() => setOpen(true)}>
        Add task
      </Button>
    );
  return (
    <form onSubmit={add} className="grid gap-2">
      <label className="sr-only" htmlFor={`qa-${statusId}`}>Task title</label>
      <input id={`qa-${statusId}`} autoFocus value={title} onChange={(e) => setTitle(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        placeholder="What needs doing?" className="h-9 rounded-sm border border-ink/30 px-3 text-sm" />
      <label className="sr-only" htmlFor={`qa-who-${statusId}`}>Assigned to</label>
      <select id={`qa-who-${statusId}`} value={assignee} onChange={(e) => setAssignee(e.target.value)} className="h-9 rounded-sm border border-ink/30 px-2 text-sm">
        <option value="">Unassigned</option>
        {users.data?.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
      </select>
      <div className="flex gap-2">
        <Button type="submit" size="sm">Add task</Button>
        <Button type="button" size="sm" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
      {msg && <p role="status" className="text-sm text-sev1">{msg}</p>}
    </form>
  );
}

function Column({ id, name, wip, cards, match, onAdded, canWrite }: {
  id: string; name: string; wip: number | null; cards: TaskCard[]; match: (t: TaskCard) => boolean; onAdded: () => void; canWrite: boolean;
}) {
  const { setNodeRef, isOver } = useDroppable({ id });
  const full = wip != null && cards.length >= wip;
  return (
    <section aria-label={name} className="flex w-72 shrink-0 flex-col rounded-lg bg-surface p-3">
      <h2 className="mb-3 flex items-baseline gap-2 text-base">
        {name}
        <span className={cn("font-mono text-sm", full ? "text-sev1" : "text-muted")}>{wip != null ? `${cards.length} / ${wip}` : cards.length}</span>
      </h2>
      <SortableContext items={cards.map((c) => c.key)} strategy={verticalListSortingStrategy}>
        <ul ref={setNodeRef} className={cn("mb-3 flex min-h-16 flex-1 flex-col gap-2 rounded-md", isOver && "bg-ink/5")}>
          {cards.map((t) => (
            <SortableCard key={t.key} t={t} dimmed={!match(t)} />
          ))}
        </ul>
      </SortableContext>
      {canWrite && <QuickAdd statusId={id} onAdded={onAdded} />}
    </section>
  );
}

export function Kanban({ view, canWrite, match, boardRef }: { view: BoardView; canWrite: boolean; match: (t: TaskCard) => boolean; boardRef: string }) {
  const qc = useQueryClient();
  const [cols, setCols] = React.useState<Cols>(() => toCols(view));
  const [active, setActive] = React.useState<TaskCard | null>(null);
  const [msg, setMsg] = React.useState("");
  const dragging = React.useRef(false);
  React.useEffect(() => {
    if (!dragging.current) setCols(toCols(view)); // server data wins when nobody is dragging
  }, [view]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const refresh = () => void qc.invalidateQueries({ queryKey: ["board", boardRef] });
  const container = (id: string, c: Cols = cols) => (id in c ? id : Object.keys(c).find((k) => c[k].some((t) => t.key === id)));

  const onStart = (e: DragStartEvent) => {
    dragging.current = true;
    setMsg("");
    setActive(Object.values(cols).flat().find((t) => t.key === e.active.id) ?? null);
  };
  const onOver = ({ active: a, over }: DragOverEvent) => {
    if (!over) return;
    const from = container(String(a.id));
    const to = container(String(over.id));
    if (!from || !to || from === to) return;
    setCols((c) => {
      const item = c[from].find((t) => t.key === a.id)!;
      const overIdx = c[to].findIndex((t) => t.key === over.id);
      const at = overIdx >= 0 ? overIdx : c[to].length;
      return { ...c, [from]: c[from].filter((t) => t.key !== a.id), [to]: [...c[to].slice(0, at), item, ...c[to].slice(at)] };
    });
  };
  const onEnd = async ({ active: a, over }: DragEndEvent) => {
    setActive(null);
    const to = container(String(a.id));
    let order = to ? cols[to] : [];
    if (over && to) {
      const oldI = order.findIndex((t) => t.key === a.id);
      const newI = order.findIndex((t) => t.key === over.id);
      if (newI >= 0 && oldI !== newI) {
        order = arrayMove(order, oldI, newI);
        setCols((c) => ({ ...c, [to]: order }));
      }
    }
    dragging.current = false;
    if (!to) return setCols(toCols(view));
    const i = order.findIndex((t) => t.key === a.id);
    const r = await api.POST("/api/v1/tasks/{key}/move", {
      params: { path: { key: String(a.id) } },
      body: { status_id: to, after_key: order[i - 1]?.key ?? null, before_key: order[i + 1]?.key ?? null },
    });
    if (!r.data) {
      setMsg(r.response.status === 409 ? ((r.error as { detail?: string })?.detail ?? "That move was refused.") : "Could not move the task.");
      setCols(toCols(view));
    }
    refresh();
  };

  return (
    <>
      <p role="status" className="mb-3 min-h-6 text-sm text-sev1">{msg}</p>
      <DndContext sensors={sensors} collisionDetection={closestCorners} onDragStart={onStart} onDragOver={onOver} onDragEnd={onEnd}
        onDragCancel={() => { dragging.current = false; setActive(null); setCols(toCols(view)); }}>
        <div className="-mx-[var(--gut)] flex gap-4 overflow-x-auto px-[var(--gut)] pb-6">
          {view.columns.map((c) => (
            <Column key={c.status.id} id={c.status.id} name={c.status.name} wip={c.status.wip_limit} cards={cols[c.status.id] ?? []}
              match={match} onAdded={refresh} canWrite={canWrite && c.status.name !== "Won't Do"} />
          ))}
        </div>
        <DragOverlay>{active ? <CardBody t={active} /> : null}</DragOverlay>
      </DndContext>
    </>
  );
}
