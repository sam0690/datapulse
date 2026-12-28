"use client";

import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { AssignDialog } from "@/features/shifts/components/assign-dialog";
import { Templates } from "@/features/shifts/components/templates";
import { useShiftTemplates, useShiftWeek } from "@/features/shifts/hooks";
import type { Shift } from "@/lib/api/types";
import { hasRole } from "@/lib/roles";
import { addDays, dayKey, dayLabel, weekStart } from "@/lib/shifts";
import { cn } from "@/lib/utils";

const TZ = "Asia/Kathmandu"; // header of the grid; each cell shows times in its own template zone

/* SHF-1/2: weekly roster. Rows are shift templates, columns are days. Leads click a cell to assign. */
export default function ShiftsPage() {
  const me = useMe();
  const isLead = hasRole(me.roles, "lead");
  const [start, setStart] = React.useState(() => weekStart(dayKey(new Date().toISOString(), TZ)));
  const [editing, setEditing] = React.useState<Shift | null>(null);

  const templates = useShiftTemplates();
  const shifts = useShiftWeek(start);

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
