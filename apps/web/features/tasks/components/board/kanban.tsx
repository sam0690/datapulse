"use client";

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCorners,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { arrayMove, sortableKeyboardCoordinates } from "@dnd-kit/sortable";
import * as React from "react";

import type { BoardView, TaskCard } from "@/lib/api/types";
import { problemDetail } from "@/lib/api/unwrap";

import { useRefreshBoard } from "../../hooks";
import { taskService } from "../../service";
import { CardBody } from "../card";
import { Column } from "./column";

type Cols = Record<string, TaskCard[]>;
const toCols = (v: BoardView): Cols => Object.fromEntries(v.columns.map((c) => [c.status.id, c.tasks]));

export function Kanban({ view, canWrite, match, boardRef }: { view: BoardView; canWrite: boolean; match: (t: TaskCard) => boolean; boardRef: string }) {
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
  const refresh = useRefreshBoard(boardRef);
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
    const r = await taskService.move(String(a.id), { status_id: to, after_key: order[i - 1]?.key ?? null, before_key: order[i + 1]?.key ?? null });
    if (!r.data) {
      setMsg(r.response.status === 409 ? problemDetail(r.error, "That move was refused.") : "Could not move the task.");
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
