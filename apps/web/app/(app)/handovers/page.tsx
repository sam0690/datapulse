"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import type { HandoverCard } from "@/lib/api/types";
import { useDebounced } from "@/lib/hooks";
import { hasRole } from "@/lib/roles";
import { HANDOVER_STATUS, HANDOVER_TONE, dayKey, dayLabel } from "@/lib/shifts";
import { cn } from "@/lib/utils";

export function HandoverStatus({ status }: { status: HandoverCard["status"] }) {
  return <span className={cn("inline-flex h-6 items-center rounded-sm border px-2 text-[13px] font-medium", HANDOVER_TONE[status])}>{HANDOVER_STATUS[status]}</span>;
}

/* SHF-9: history by text, shift, status and person, plus the two things a person on shift needs first:
   handovers waiting for them, and a button to write their own. */
export default function Handovers() {
  const me = useMe();
  const router = useRouter();
  const [f, setF] = React.useState({ q: "", status: "", shift: "", mine: false });
  const q = useDebounced(f.q, 250);
  const [msg, setMsg] = React.useState("");

  const incoming = useQuery({
    queryKey: ["handovers", "incoming"],
    queryFn: async () => (await api.GET("/api/v1/handovers", { params: { query: { incoming: true } } })).data ?? [],
  });
  const list = useQuery({
    queryKey: ["handovers", q, f.status, f.shift, f.mine],
    queryFn: async () =>
      (await api.GET("/api/v1/handovers", {
        params: { query: { q: q || undefined, status: (f.status || undefined) as never, shift: f.shift || undefined, user_id: f.mine ? me.id : undefined, limit: 50 } },
      })).data ?? [],
  });
  /* Shifts I am primary on that have started within the last day: the handovers I may write. */
  const mine = useQuery({
    queryKey: ["shifts", "mine-recent"],
    queryFn: async () => {
      const to = new Date();
      const from = new Date(to.getTime() - 24 * 3600_000);
      const all = (await api.GET("/api/v1/shifts", { params: { query: { from: from.toISOString(), to: to.toISOString() } } })).data ?? [];
      return all.filter((s) => s.primary?.id === me.id && new Date(s.starts_at) <= to);
    },
  });
  const templates = useQuery({
    queryKey: ["shift-templates"],
    queryFn: async () => (await api.GET("/api/v1/shift-templates")).data ?? [],
  });

  async function write(shiftId: string) {
    const r = await api.POST("/api/v1/handovers/draft", { body: { shift_instance_id: shiftId } });
    if (r.data) router.push(`/handovers/${r.data.id}`);
    else setMsg("Could not start the handover.");
  }

  return (
    <>
      <h1 className="mb-8 text-4xl">Handovers</h1>

      {(incoming.data?.length ?? 0) > 0 && (
        <section aria-labelledby="inc" className="mb-10 border border-action p-4">
          <h2 id="inc" className="mb-2 text-xl">Waiting for you</h2>
          <ul className="divide-y divide-line">
            {incoming.data?.map((h) => (
              <li key={h.id} className="flex items-center gap-3 py-2 text-sm">
                <Link href={`/handovers/${h.id}`} className="link font-mono">{h.key}</Link>
                <span className="text-muted">from {h.from_user.full_name}</span>
                <Button asChild size="sm" className="ml-auto"><Link href={`/handovers/${h.id}`}>Review</Link></Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {hasRole(me.roles, "monitor") && (mine.data?.length ?? 0) > 0 && (
        <section aria-labelledby="wr" className="mb-10">
          <h2 id="wr" className="mb-3 text-xl">Write a handover</h2>
          <div className="flex flex-wrap items-center gap-3">
            {mine.data?.map((s) => (
              <Button key={s.id} variant="secondary" onClick={() => write(s.id)}>
                {s.name}, {dayLabel(dayKey(s.starts_at, s.timezone))}
              </Button>
            ))}
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </section>
      )}

      <div className="mb-6 grid gap-4 md:grid-cols-[1fr_180px_180px_auto] md:items-end">
        <Field label="Search notes and risks" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        <Select label="Status" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
          <option value="">Any</option>
          {Object.entries(HANDOVER_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Select label="Shift" value={f.shift} onChange={(e) => setF({ ...f, shift: e.target.value })}>
          <option value="">Any</option>
          {templates.data?.map((t) => <option key={t.id} value={t.name}>{t.name}</option>)}
        </Select>
        <label className="flex h-12 items-center gap-2 text-sm">
          <input type="checkbox" className="size-4" checked={f.mine} onChange={(e) => setF({ ...f, mine: e.target.checked })} /> Mine only
        </label>
      </div>

      <ul className="divide-y divide-line border-y border-line" data-testid="handover-list">
        {list.data?.map((h) => (
          <li key={h.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Link href={`/handovers/${h.id}`} className="link font-mono">{h.key}</Link>
            <span className="text-muted">{h.from_user.full_name} → {h.to_user?.full_name ?? "unassigned"}</span>
            <span className="min-w-0 flex-1 truncate text-muted">{h.summary}</span>
            <HandoverStatus status={h.status} />
          </li>
        ))}
        {list.data?.length === 0 && <li className="py-4 text-muted">No handovers match.</li>}
      </ul>
    </>
  );
}
