"use client";

import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import type { DocAsset } from "@/lib/api/types";

const TYPES = ["table", "view", "file", "topic", "api", "dashboard", "model", "other"] as const;

/* DOC-3: pick registered assets for a stage, or register a new one on the spot. */
export function AssetPicker({ label, value, onChange, assets }: { label: string; value: string[]; onChange: (v: string[]) => void; assets: DocAsset[] }) {
  const qc = useQueryClient();
  const [adding, setAdding] = React.useState(false);
  const [v, setV] = React.useState({ system: "", name: "", asset_type: "table" as (typeof TYPES)[number] });
  const [msg, setMsg] = React.useState("");
  const byId = new Map(assets.map((a) => [a.id, a]));

  async function create() {
    const r = await api.POST("/api/v1/assets", { body: v });
    if (r.data) {
      await qc.invalidateQueries({ queryKey: ["assets"] });
      onChange([...value, r.data.id]);
      setAdding(false);
      setV({ ...v, name: "" });
      setMsg("");
    } else setMsg(((r.error as { detail?: string })?.detail) ?? "Could not register the asset.");
  }

  return (
    <div className="grid gap-2">
      <span className="text-sm font-medium">{label}</span>
      <ul className="flex flex-wrap gap-2">
        {value.map((id) => (
          <li key={id} className="flex items-center gap-2 rounded-sm border border-line px-2 py-1 text-sm">
            <span>{byId.get(id)?.name ?? id}</span>
            {byId.get(id)?.contains_pii && <span className="text-sev2">PII</span>}
            <button type="button" aria-label={`Remove ${byId.get(id)?.name ?? "asset"}`} className="text-muted hover:text-ink" onClick={() => onChange(value.filter((x) => x !== id))}>×</button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-end gap-2">
        <Select label={`Add to ${label.toLowerCase()}`} value="" onChange={(e) => e.target.value && onChange([...value, e.target.value])} className="h-10 text-sm">
          <option value="">Choose an asset…</option>
          {assets.filter((a) => !value.includes(a.id)).map((a) => <option key={a.id} value={a.id}>{a.system}: {a.name}</option>)}
        </Select>
        <Button type="button" size="sm" variant="secondary" onClick={() => setAdding(!adding)}>New asset</Button>
      </div>
      {adding && (
        <div className="grid gap-3 rounded-sm border border-line p-3 sm:grid-cols-3">
          <Field label="System" value={v.system} onChange={(e) => setV({ ...v, system: e.target.value })} />
          <Field label="Name" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
          <Select label="Type" value={v.asset_type} onChange={(e) => setV({ ...v, asset_type: e.target.value as (typeof TYPES)[number] })}>{TYPES.map((t) => <option key={t}>{t}</option>)}</Select>
          <div className="flex items-center gap-3 sm:col-span-3">
            <Button type="button" size="sm" disabled={!v.system.trim() || !v.name.trim()} onClick={create}>Register asset</Button>
            <p role="status" className="text-sm text-sev1">{msg}</p>
          </div>
        </div>
      )}
    </div>
  );
}
