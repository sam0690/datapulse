import * as React from "react";

import { Button } from "@/components/ui/button";
import { useUsers } from "@/features/users/hooks";

import { taskService } from "../../service";

export function QuickAdd({ statusId, onAdded }: { statusId: string; onAdded: () => void }) {
  const [open, setOpen] = React.useState(false);
  const [title, setTitle] = React.useState("");
  const [msg, setMsg] = React.useState("");
  const [assignee, setAssignee] = React.useState("");
  const users = useUsers();
  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    const r = await taskService.create({ title: title.trim(), status_id: statusId, assignee_id: assignee || null });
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
