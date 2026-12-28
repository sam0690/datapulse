"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { useUsers } from "@/features/users/hooks";
import type { Shift } from "@/lib/api/types";
import { dayKey, dayLabel, hm } from "@/lib/shifts";
import { cn } from "@/lib/utils";

import { useAssignShift } from "../hooks";

export function AssignDialog({ shift, onClose }: { shift: Shift; onClose: () => void }) {
  const assign = useAssignShift();
  const [picked, setPicked] = React.useState(new Set(shift.assignees.map((a) => a.user.id)));
  const [primary, setPrimary] = React.useState(shift.primary?.id ?? "");
  const [msg, setMsg] = React.useState("");
  const users = useUsers();

  async function save() {
    const r = await assign(shift.id, { user_ids: [...picked], primary_id: primary && picked.has(primary) ? primary : null });
    if (r.data) onClose();
    else setMsg("Could not save the roster.");
  }
  const toggle = (id: string) => {
    const n = new Set(picked);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    setPicked(n);
    if (primary === id && !n.has(id)) setPrimary("");
  };

  return (
    <Dialog.Root open onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-20 bg-ink/30" />
        <Dialog.Content aria-describedby={undefined} className="fixed left-1/2 top-24 z-20 w-[min(520px,calc(100vw-32px))] -translate-x-1/2 rounded-lg border border-line bg-bg p-6">
          <Dialog.Title className="mb-1 text-2xl">{shift.name} shift</Dialog.Title>
          <p className="mb-4 text-sm text-muted">{dayLabel(dayKey(shift.starts_at, shift.timezone))}, {hm(shift.starts_at, shift.timezone)}–{hm(shift.ends_at, shift.timezone)}</p>
          <ul className="mb-4 max-h-80 divide-y divide-line overflow-auto border-y border-line">
            {users.data?.filter((u) => u.is_active).map((u) => (
              <li key={u.id} className="flex items-center gap-3 py-2 text-sm">
                <input id={`u-${u.id}`} type="checkbox" checked={picked.has(u.id)} onChange={() => toggle(u.id)} className="size-4" />
                <label htmlFor={`u-${u.id}`} className="flex-1">{u.full_name}</label>
                <label className={cn("flex items-center gap-2", !picked.has(u.id) && "opacity-40")}>
                  <input type="radio" name="primary" checked={primary === u.id} disabled={!picked.has(u.id)} onChange={() => setPrimary(u.id)} className="size-4" />
                  Primary
                </label>
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-3">
            <Button onClick={save}>Save roster</Button>
            <Dialog.Close asChild><Button variant="secondary">Cancel</Button></Dialog.Close>
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
