"use client";

import { Select } from "@/components/ui/select";
import { usePipelineOptions } from "@/features/pipelines/hooks";
import { useUsers } from "@/features/users/hooks";
import type { Task } from "@/lib/api/types";
import { PRIORITIES, PRIORITY_LABEL, TYPES, TYPE_LABEL } from "@/lib/tasks";
import { cn } from "@/lib/utils";

import { useBoardStatuses, type useTaskActions } from "../../hooks";

export function Fields({ t, act, canWrite }: { t: Task; act: ReturnType<typeof useTaskActions>; canWrite: boolean }) {
  const statuses = useBoardStatuses(t.board_key);
  const users = useUsers();
  const pipes = usePipelineOptions();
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
