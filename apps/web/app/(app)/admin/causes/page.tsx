"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { api } from "@/lib/api/client";

/* ADM-2: the categories incidents are classified with. Retire instead of delete: history keeps its label. */
export default function Causes() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["admin-causes"], queryFn: async () => (await api.GET("/api/v1/admin/cause-categories")).data ?? [] });
  const [v, setV] = React.useState({ name: "", description: "" });
  const [msg, setMsg] = React.useState("");
  const refresh = (data: unknown) => {
    qc.setQueryData(["admin-causes"], data);
    void qc.invalidateQueries({ queryKey: ["cause-categories"] });
  };

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/admin/cause-categories", { body: { name: v.name, description: v.description || null } });
    if (r.data) {
      refresh(r.data);
      setV({ name: "", description: "" });
      setMsg("");
    } else setMsg(((r.error as { detail?: string })?.detail) ?? "Could not add it.");
  }
  async function setActive(id: number, is_active: boolean) {
    const r = await api.PATCH("/api/v1/admin/cause-categories/{cause_id}", { params: { path: { cause_id: id } }, body: { is_active } });
    if (r.data) refresh(r.data);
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
            <Button size="sm" variant="secondary" onClick={() => setActive(c.id, !c.is_active)}>{c.is_active ? "Retire" : "Restore"}</Button>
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
