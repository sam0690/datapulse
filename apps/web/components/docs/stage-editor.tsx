"use client";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { ApiUser, DocAsset } from "@/lib/api/types";

import { AssetPicker } from "./asset-picker";

export const STAGE_TYPES = ["extract", "validate", "transform", "load", "publish", "quality_check", "notify", "custom"] as const;

export type StageDraft = {
  key: string; // stable client key; the saved id for existing stages
  id?: string;
  name: string;
  stage_type: (typeof STAGE_TYPES)[number];
  description: string;
  technology: string;
  orchestrator_task_id: string;
  owner_user_id: string;
  runtime_min: string;
  retry_policy: string;
  failure_handling: string;
  runbook: string;
  quality_checks: { name: string; rule: string; severity: "info" | "warn" | "critical" }[];
  inputs: string[];
  outputs: string[];
  after: string[]; // keys of the stages this one waits for
  canvas_x: number | null;
  canvas_y: number | null;
};

export const blankStage = (): StageDraft => ({
  key: crypto.randomUUID(), name: "", stage_type: "custom", description: "", technology: "", orchestrator_task_id: "", owner_user_id: "",
  runtime_min: "", retry_policy: "", failure_handling: "", runbook: "", quality_checks: [], inputs: [], outputs: [], after: [], canvas_x: null, canvas_y: null,
});

type Props = {
  stage: StageDraft;
  index: number;
  count: number;
  others: StageDraft[];
  assets: DocAsset[];
  users: ApiUser[];
  onChange: (s: StageDraft) => void;
  onMove: (dir: -1 | 1) => void;
  onRemove: () => void;
};

export function StageEditor({ stage: s, index, count, others, assets, users, onChange, onMove, onRemove }: Props) {
  const ask = useConfirm();
  const set = <K extends keyof StageDraft>(k: K, v: StageDraft[K]) => onChange({ ...s, [k]: v });
  const text = (k: "name" | "technology" | "orchestrator_task_id" | "retry_policy" | "failure_handling" | "runtime_min") => (e: React.ChangeEvent<HTMLInputElement>) => set(k, e.target.value);
  return (
    <fieldset className="grid gap-4 border border-line p-4" data-testid={`stage-${index}`}>
      <legend className="px-2 text-sm font-medium">Stage {index + 1}{s.name && `: ${s.name}`}</legend>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" value={s.name} onChange={text("name")} />
        <Select label="Type" value={s.stage_type} onChange={(e) => set("stage_type", e.target.value as StageDraft["stage_type"])}>
          {STAGE_TYPES.map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
        </Select>
        <Field label="Technology" placeholder="dbt model, Spark job, SQL…" value={s.technology} onChange={text("technology")} />
        <Field label="Orchestrator task id" value={s.orchestrator_task_id} onChange={text("orchestrator_task_id")} />
        <Select label="Owner" value={s.owner_user_id} onChange={(e) => set("owner_user_id", e.target.value)}>
          <option value="">Pipeline owner</option>
          {users.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
        </Select>
        <Field label="Expected runtime (minutes)" type="number" min={0} value={s.runtime_min} onChange={text("runtime_min")} />
        <Field label="Retry policy" value={s.retry_policy} onChange={text("retry_policy")} />
        <Field label="On failure" value={s.failure_handling} onChange={text("failure_handling")} />
      </div>
      <Textarea label="What it does (markdown)" rows={3} value={s.description} onChange={(e) => set("description", e.target.value)} />
      <Textarea label="Runbook (markdown)" rows={3} value={s.runbook} onChange={(e) => set("runbook", e.target.value)} />

      <div className="grid gap-4 sm:grid-cols-2">
        <AssetPicker label="Inputs" value={s.inputs} onChange={(v) => set("inputs", v)} assets={assets} />
        <AssetPicker label="Outputs" value={s.outputs} onChange={(v) => set("outputs", v)} assets={assets} />
      </div>

      {others.length > 0 && (
        <div className="grid gap-2">
          <span className="text-sm font-medium">Runs after</span>
          <div className="flex flex-wrap gap-4">
            {others.map((o) => (
              <label key={o.key} className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" checked={s.after.includes(o.key)} onChange={(e) => set("after", e.target.checked ? [...s.after, o.key] : s.after.filter((k) => k !== o.key))} />
                {o.name || "Unnamed stage"}
              </label>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-2">
        <span className="text-sm font-medium">Quality checks</span>
        {s.quality_checks.map((q, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[1fr_2fr_120px_auto] sm:items-end">
            <Field label="Check" value={q.name} onChange={(e) => set("quality_checks", s.quality_checks.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
            <Field label="Rule" value={q.rule} onChange={(e) => set("quality_checks", s.quality_checks.map((x, j) => (j === i ? { ...x, rule: e.target.value } : x)))} />
            <Select label="Severity" value={q.severity} onChange={(e) => set("quality_checks", s.quality_checks.map((x, j) => (j === i ? { ...x, severity: e.target.value as typeof q.severity } : x)))}>
              <option value="info">info</option><option value="warn">warn</option><option value="critical">critical</option>
            </Select>
            <Button type="button" size="sm" variant="secondary" onClick={() => set("quality_checks", s.quality_checks.filter((_, j) => j !== i))}>Remove</Button>
          </div>
        ))}
        <div><Button type="button" size="sm" variant="secondary" onClick={() => set("quality_checks", [...s.quality_checks, { name: "", rule: "", severity: "warn" }])}>Add check</Button></div>
      </div>

      <div className="flex gap-2">
        <Button type="button" size="sm" variant="secondary" disabled={index === 0} onClick={() => onMove(-1)}>Move up</Button>
        <Button type="button" size="sm" variant="secondary" disabled={index === count - 1} onClick={() => onMove(1)}>Move down</Button>
        <Button type="button" size="sm" variant="secondary" className="ml-auto" onClick={async () => (await ask({ title: `Remove stage ${index + 1}?`, body: "Its details are lost when you save the doc.", action: "Remove stage" })) && onRemove()}>Remove stage</Button>
      </div>
    </fieldset>
  );
}
