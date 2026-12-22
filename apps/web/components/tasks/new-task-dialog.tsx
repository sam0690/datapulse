"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { PRIORITIES, PRIORITY_LABEL, TYPES, TYPE_LABEL } from "@/lib/tasks";

export function NewTaskDialog({ board }: { board: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const [open, setOpen] = React.useState(false);
  const [msg, setMsg] = React.useState("");
  const [v, setV] = React.useState({ title: "", description: "", type: "task", priority: "medium", assignee_id: "", due_date: "" });
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setV({ ...v, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/tasks", {
      body: {
        board, title: v.title.trim(), description: v.description || null, type: v.type as never, priority: v.priority as never,
        assignee_id: v.assignee_id || null, due_date: v.due_date || null,
      },
    });
    if (r.data) {
      setOpen(false);
      setV({ title: "", description: "", type: "task", priority: "medium", assignee_id: "", due_date: "" });
      await qc.invalidateQueries({ queryKey: ["board"] });
      await qc.invalidateQueries({ queryKey: ["tasks"] });
      router.push(`/tasks/${r.data.key}`);
    } else setMsg(((r.error as { detail?: string })?.detail) ?? "Could not create the task.");
  }

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button>New task</Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-20 bg-ink/30" />
        <Dialog.Content aria-describedby={undefined} className="fixed left-1/2 top-24 z-20 w-[min(560px,calc(100vw-32px))] -translate-x-1/2 rounded-lg border border-line bg-bg p-6">
          <Dialog.Title className="mb-5 text-2xl">New task</Dialog.Title>
          <form onSubmit={submit} className="grid gap-4">
            <Field label="Title" value={v.title} onChange={set("title")} autoFocus />
            <Textarea label="Description" rows={3} value={v.description} onChange={set("description")} />
            <div className="grid grid-cols-2 gap-4">
              <Select label="Type" value={v.type} onChange={set("type")}>
                {TYPES.map((t) => <option key={t} value={t}>{TYPE_LABEL[t]}</option>)}
              </Select>
              <Select label="Priority" value={v.priority} onChange={set("priority")}>
                {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
              </Select>
              <Select label="Assignee" value={v.assignee_id} onChange={set("assignee_id")}>
                <option value="">Unassigned</option>
                {users.data?.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
              <Field label="Due date" type="date" value={v.due_date} onChange={set("due_date")} />
            </div>
            <div className="flex items-center gap-3">
              <Button type="submit" disabled={!v.title.trim()}>Create task</Button>
              <Dialog.Close asChild><Button type="button" variant="secondary">Cancel</Button></Dialog.Close>
              <p role="status" className="text-sm text-sev1">{msg}</p>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
