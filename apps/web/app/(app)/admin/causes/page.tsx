"use client";

import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { useAdminCauses, useCauseActions } from "@/features/causes/hooks";
import { problemDetail } from "@/lib/api/unwrap";

/* ADM-2: the categories incidents are classified with. Retire instead of delete: history keeps its label. */
export default function Causes() {
  const list = useAdminCauses();
  const actions = useCauseActions();
  const [v, setV] = React.useState({ name: "", description: "" });
  const [msg, setMsg] = React.useState("");

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await actions.create({ name: v.name, description: v.description || null });
    if (r.data) {
      setV({ name: "", description: "" });
      setMsg("");
    } else setMsg(problemDetail(r.error, "Could not add it."));
  }

  return (
    <>
      <h1 className="mb-8 text-4xl">Cause categories</h1>
      <ul className="mb-10 divide-y divide-line border-y border-line">
        {list.data?.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <span className={c.is_active ? "font-medium" : "font-medium text-muted line-through"}>{c.name}</span>
            <span className="min-w-0 flex-1 truncate text-muted">{c.description}</span>
            <span className="text-muted">{c.incidents} incidents</span>
            {!c.is_active && <Badge tone="muted">Retired</Badge>}
            <Button size="sm" variant="secondary" onClick={() => actions.setActive(c.id, !c.is_active)}>{c.is_active ? "Retire" : "Restore"}</Button>
          </li>
        ))}
      </ul>
      <form onSubmit={add} className="flex flex-wrap items-end gap-4">
        <Field label="Name" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
        <Field label="Description" value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} />
        <Button type="submit" disabled={!v.name.trim()}>Add category</Button>
        <p role="status" className="text-sm text-sev1">{msg}</p>
      </form>
    </>
  );
}
