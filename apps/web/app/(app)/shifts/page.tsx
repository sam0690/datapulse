"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { api } from "@/lib/api/client";
import type { Shift, ShiftTemplate } from "@/lib/api/types";
import { hasRole } from "@/lib/roles";
import { addDays, dayKey, dayLabel, hm, weekStart } from "@/lib/shifts";
import { cn } from "@/lib/utils";

const TZ = "Asia/Kathmandu"; // header of the grid; each cell shows times in its own template zone

/* SHF-1/2: weekly roster. Rows are shift templates, columns are days. Leads click a cell to assign. */
export default function ShiftsPage() {
  const me = useMe();
  const isLead = hasRole(me.roles, "lead");
  const [start, setStart] = React.useState(() => weekStart(dayKey(new Date().toISOString(), TZ)));
  const [editing, setEditing] = React.useState<Shift | null>(null);

  const templates = useQuery({
    queryKey: ["shift-templates"],
    queryFn: async () => (await api.GET("/api/v1/shift-templates")).data ?? [],
  });
  const shifts = useQuery({
    queryKey: ["shifts", start],
    queryFn: async () => {
      const from = new Date(start + "T00:00:00+05:45").toISOString();
      const to = new Date(addDays(start, 8) + "T00:00:00+05:45").toISOString();
      return (await api.GET("/api/v1/shifts", { params: { query: { from, to } } })).data ?? [];
    },
  });

  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  const cell = new Map((shifts.data ?? []).map((s) => [`${s.template_id}|${dayKey(s.starts_at, s.timezone)}`, s]));
  const now = Date.now();
  const active = (templates.data ?? []).filter((t) => t.is_active);

  return (
    <>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-4xl">Shifts</h1>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="secondary" onClick={() => setStart(addDays(start, -7))}>Previous week</Button>
          <Button size="sm" variant="secondary" onClick={() => setStart(weekStart(dayKey(new Date().toISOString(), TZ)))}>This week</Button>
          <Button size="sm" variant="secondary" onClick={() => setStart(addDays(start, 7))}>Next week</Button>
        </div>
      </div>

      <div className="overflow-x-auto border-y border-line">
        <table className="w-full min-w-[900px] table-fixed text-sm" data-testid="roster">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="w-32 py-2 pr-3 font-medium">Shift</th>
              {days.map((d) => <th key={d} className="px-2 py-2 font-medium">{dayLabel(d)}</th>)}
            </tr>
          </thead>
          <tbody>
            {active.map((t) => (
              <tr key={t.id} className="border-b border-line last:border-0 align-top">
                <th scope="row" className="py-3 pr-3 text-left font-medium">
                  {t.name}
                  <span className="block font-mono text-xs font-normal text-muted">{t.start_time.slice(0, 5)}–{t.end_time.slice(0, 5)}</span>
                </th>
                {days.map((d) => {
                  const s = cell.get(`${t.id}|${d}`);
                  if (!s || !t.days_of_week.includes(((new Date(d + "T00:00:00Z").getUTCDay() + 6) % 7) + 1)) return <td key={d} className="px-2 py-3 text-muted">–</td>;
                  const live = new Date(s.starts_at).getTime() <= now && now < new Date(s.ends_at).getTime();
                  return (
                    <td key={d} className="p-1">
                      <button
                        type="button"
                        disabled={!isLead}
                        onClick={() => setEditing(s)}
                        data-testid={`cell-${t.name}-${d}`}
                        className={cn(
                          "block min-h-16 w-full rounded-sm border p-2 text-left",
                          live ? "border-action" : "border-line",
                          isLead && "hover:border-ink",
                        )}
                      >
                        {s.primary ? <span className="block font-medium">{s.primary.full_name}</span> : <span className="block text-sev2">No primary</span>}
                        {s.assignees.filter((a) => !a.is_primary).map((a) => <span key={a.user.id} className="block text-muted">{a.user.full_name}</span>)}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-sm text-muted">Times are in each shift’s own timezone ({TZ}). One primary on-call per shift writes the handover for it.</p>

      {isLead && <Templates templates={templates.data ?? []} />}
      {editing && <AssignDialog shift={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function AssignDialog({ shift, onClose }: { shift: Shift; onClose: () => void }) {
  const qc = useQueryClient();
  const [picked, setPicked] = React.useState(new Set(shift.assignees.map((a) => a.user.id)));
  const [primary, setPrimary] = React.useState(shift.primary?.id ?? "");
  const [msg, setMsg] = React.useState("");
  const users = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [],
  });

  async function save() {
    const r = await api.PUT("/api/v1/shifts/{shift_id}/assignments", {
      params: { path: { shift_id: shift.id } },
      body: { user_ids: [...picked], primary_id: primary && picked.has(primary) ? primary : null },
    });
    if (r.data) {
      await qc.invalidateQueries({ queryKey: ["shifts"] });
      onClose();
    } else setMsg("Could not save the roster.");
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

function Templates({ templates }: { templates: ShiftTemplate[] }) {
  const ask = useConfirm();
  const qc = useQueryClient();
  const [v, setV] = React.useState({ name: "", start_time: "09:00", end_time: "17:00" });
  const [msg, setMsg] = React.useState("");
  const [editId, setEditId] = React.useState<string | null>(null);
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ["shift-templates"] }), qc.invalidateQueries({ queryKey: ["shifts"] })]);

  const blank = { name: "", start_time: "09:00", end_time: "17:00" };
  const reset = () => {
    setEditId(null);
    setV(blank);
    setMsg("");
  };
  async function save(e: React.FormEvent) {
    e.preventDefault();
    const r = editId
      ? await api.PATCH("/api/v1/shift-templates/{template_id}", { params: { path: { template_id: editId } }, body: v })
      : await api.POST("/api/v1/shift-templates", { body: v });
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
    const r = await api.DELETE("/api/v1/shift-templates/{template_id}", { params: { path: { template_id: t.id } } });
    if (r.response.ok) {
      if (editId === t.id) reset();
      else setMsg("");
      await refresh();
    } else setMsg(r.response.status === 409 ? "This shift has handovers, so it cannot be deleted. Deactivate it instead." : "Could not delete the shift.");
  }
  async function toggle(t: ShiftTemplate) {
    await api.PATCH("/api/v1/shift-templates/{template_id}", { params: { path: { template_id: t.id } }, body: { is_active: !t.is_active } });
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
