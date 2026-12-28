"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import type { ShiftTemplate } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { useRefreshShifts } from "../hooks";
import { shiftTemplateService } from "../service";

export function Templates({ templates }: { templates: ShiftTemplate[] }) {
  const ask = useConfirm();
  const [v, setV] = React.useState({ name: "", start_time: "09:00", end_time: "17:00" });
  const [msg, setMsg] = React.useState("");
  const [editId, setEditId] = React.useState<string | null>(null);
  const refresh = useRefreshShifts();

  const blank = { name: "", start_time: "09:00", end_time: "17:00" };
  const reset = () => {
    setEditId(null);
    setV(blank);
    setMsg("");
  };
  async function save(e: React.FormEvent) {
    e.preventDefault();
    const r = editId ? await shiftTemplateService.update(editId, v) : await shiftTemplateService.create(v);
    if (r.data) {
      reset();
      await refresh();
    } else setMsg("Could not save the shift.");
  }
  function edit(t: ShiftTemplate) {
    setEditId(t.id);
    setV({ name: t.name, start_time: t.start_time.slice(0, 5), end_time: t.end_time.slice(0, 5) });
    setMsg("");
  }
  async function remove(t: ShiftTemplate) {
    if (!(await ask({ title: `Delete the ${t.name} shift?`, body: "Its roster is removed too. This cannot be undone.", action: "Delete shift" }))) return;
    const r = await shiftTemplateService.remove(t.id);
    if (r.response.ok) {
      if (editId === t.id) reset();
      else setMsg("");
      await refresh();
    } else setMsg(r.response.status === 409 ? "This shift has handovers, so it cannot be deleted. Deactivate it instead." : "Could not delete the shift.");
  }
  async function toggle(t: ShiftTemplate) {
    await shiftTemplateService.update(t.id, { is_active: !t.is_active });
    await refresh();
  }

  return (
    <section aria-labelledby="tpl" className="mt-16">
      <h2 id="tpl" className="mb-4 text-2xl">Shift templates</h2>
      <ul className="mb-6 divide-y divide-line border-y border-line">
        {templates.map((t) => (
          <li key={t.id} className="flex items-center gap-4 py-2 text-sm">
            <span className={cn("w-32 font-medium", !t.is_active && "text-muted line-through")}>{t.name}</span>
            <span className="font-mono text-muted">{t.start_time.slice(0, 5)}–{t.end_time.slice(0, 5)} {t.timezone}</span>
            <Button size="sm" variant="secondary" className="ml-auto" onClick={() => edit(t)}>Edit</Button>
            <Button size="sm" variant="secondary" onClick={() => toggle(t)}>{t.is_active ? "Deactivate" : "Activate"}</Button>
            <Button size="sm" variant="secondary" onClick={() => void remove(t)}>Delete</Button>
          </li>
        ))}
      </ul>
      <form onSubmit={save} className="flex flex-wrap items-end gap-4">
        <Field label="Name" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
        <Field label="Starts" type="time" value={v.start_time} onChange={(e) => setV({ ...v, start_time: e.target.value })} />
        <Field label="Ends" type="time" value={v.end_time} onChange={(e) => setV({ ...v, end_time: e.target.value })} />
        <Button type="submit" disabled={!v.name.trim()}>{editId ? "Save shift" : "Add shift"}</Button>
        {editId && <Button type="button" variant="secondary" onClick={reset}>Cancel</Button>}
        <p role="status" className="text-sm text-sev1">{msg}</p>
      </form>
    </section>
  );
}
