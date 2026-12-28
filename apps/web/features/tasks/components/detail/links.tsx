"use client";

import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import type { Task } from "@/lib/api/types";
import { problemDetail } from "@/lib/api/unwrap";

import { taskService } from "../../service";
import { Section } from "./section";

const LINK_LABEL = { blocks: "Blocks", is_blocked_by: "Is blocked by", relates_to: "Relates to", duplicates: "Duplicates" } as const;

export function Links({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const ask = useConfirm();
  const [to, setTo] = React.useState("");
  const [type, setType] = React.useState<keyof typeof LINK_LABEL>("blocks");
  const [msg, setMsg] = React.useState("");
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await taskService.addLink(t.key, { to_key: to.trim(), link_type: type });
    if (r.data) { setTo(""); setMsg(""); refresh(); }
    else setMsg(problemDetail(r.error, "Could not link the tasks."));
  }
  async function remove(id: string) {
    if (!(await ask({ title: "Remove this task link?", action: "Remove" }))) return;
    await taskService.removeLink(t.key, id);
    refresh();
  }
  return (
    <Section title="Linked tasks">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.links.map((l) => (
          <li key={l.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <span className="w-28 text-muted">{LINK_LABEL[l.link_type]}</span>
            <Link href={`/tasks/${l.other.key}`} className="link font-mono">{l.other.key}</Link>
            <span className="min-w-0 flex-1 truncate">{l.other.title}</span>
            <span className="text-muted">{l.other.status.name}</span>
            {canWrite && <button type="button" className="text-muted underline hover:text-ink" onClick={() => remove(l.id)}>Remove</button>}
          </li>
        ))}
        {t.links.length === 0 && <li className="py-3 text-muted">No linked tasks.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Select label="This task" value={type} onChange={(e) => setType(e.target.value as keyof typeof LINK_LABEL)}>
            {Object.entries(LINK_LABEL).map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </Select>
          <Field label="Task key, e.g. DM-12" value={to} onChange={(e) => setTo(e.target.value)} className="w-44" />
          <Button type="submit" size="sm" disabled={!to.trim()}>Link task</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}
