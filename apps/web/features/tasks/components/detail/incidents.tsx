"use client";

import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import type { Task } from "@/lib/api/types";
import { problemDetail } from "@/lib/api/unwrap";

import { taskService } from "../../service";
import { Section } from "./section";

export function Incidents({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const ask = useConfirm();
  const [key, setKey] = React.useState("");
  const [msg, setMsg] = React.useState("");
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await taskService.addIncident(t.key, key.trim());
    if (r.data) { setKey(""); setMsg(""); refresh(); }
    else setMsg(problemDetail(r.error, "Could not link the incident."));
  }
  async function remove(ik: string) {
    if (!(await ask({ title: `Unlink ${ik}?`, action: "Unlink" }))) return;
    await taskService.removeIncident(t.key, ik);
    refresh();
  }
  return (
    <Section title="Linked incidents">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.incidents.map((i) => (
          <li key={i.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Link href={`/incidents/${i.key}`} className="link font-mono">{i.key}</Link>
            <span className="min-w-0 flex-1 truncate">{i.title}</span>
            <SeverityBadge severity={i.severity as "sev1"} />
            <StatusPill status={i.status as "open"} />
            {canWrite && <button type="button" className="text-muted underline hover:text-ink" onClick={() => remove(i.key)}>Unlink</button>}
          </li>
        ))}
        {t.incidents.length === 0 && <li className="py-3 text-muted">Not linked to an incident.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Field label="Incident key, e.g. INC-1002" value={key} onChange={(e) => setKey(e.target.value)} className="w-56" />
          <Button type="submit" size="sm" disabled={!key.trim()}>Link incident</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}
