"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { DocMarkdown } from "@/components/docs/doc-markdown";
import { StageEditor, blankStage, type StageDraft } from "@/components/docs/stage-editor";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { PipelineDoc } from "@/lib/api/types";

type Overview = {
  purpose: string; business_owner: string; sla_ready_by: string; sla_timezone: string; consumers: string;
  monitoring_notes: string; escalation: string; secrets_used: string; review_interval_days: string;
  extra: { title: string; body: string }[];
};
type Dep = { id: string; type: "data" | "schedule" | "sensor" };

const overviewOf = (d: PipelineDoc): Overview => ({
  purpose: d.purpose ?? "", business_owner: d.business_owner ?? "", sla_ready_by: d.sla_ready_by?.slice(0, 5) ?? "", sla_timezone: d.sla_timezone ?? "",
  consumers: d.consumers ?? "", monitoring_notes: d.monitoring_notes ?? "", escalation: d.escalation ?? "", secrets_used: d.secrets_used ?? "",
  review_interval_days: String(d.review_interval_days), extra: (d.extra_sections ?? []).map((x) => ({ title: x.title, body: x.body ?? "" })),
});

const stagesOf = (d: PipelineDoc): StageDraft[] =>
  d.stages.map((s) => ({
    key: s.id, id: s.id, name: s.name, stage_type: s.stage_type, description: s.description ?? "", technology: s.technology ?? "",
    orchestrator_task_id: s.orchestrator_task_id ?? "", owner_user_id: s.owner_user_id ?? "",
    runtime_min: s.expected_runtime_s == null ? "" : String(Math.round(s.expected_runtime_s / 60)),
    retry_policy: s.retry_policy ?? "", failure_handling: s.failure_handling ?? "", runbook: s.runbook ?? "",
    quality_checks: (s.quality_checks ?? []).map((q) => ({ name: q.name, rule: q.rule ?? "", severity: q.severity ?? "warn" })),
    inputs: s.inputs.map((a) => a.id), outputs: s.outputs.map((a) => a.id),
    after: d.edges.filter((e) => e.to_stage_id === s.id).map((e) => e.from_stage_id),
    canvas_x: s.canvas_x ?? null, canvas_y: s.canvas_y ?? null,
  }));

/* DOC-5: structured form on the left, the generated doc on the right. The preview is the server's own render
   of what was last saved, so it can never differ from what gets exported. */
export default function DocEditor() {
  const { slug } = useParams<{ slug: string }>();
  const qc = useQueryClient();
  const { data: doc } = useQuery({
    queryKey: ["doc", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}/doc", { params: { path: { ref: slug } } })).data ?? null,
  });
  const assets = useQuery({ queryKey: ["assets"], queryFn: async () => (await api.GET("/api/v1/assets", { params: { query: { limit: 200 } } })).data ?? [] });
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [] });
  const pipelines = useQuery({ queryKey: ["pipelines", "picker"], queryFn: async () => (await api.GET("/api/v1/pipelines", { params: { query: { limit: 200 } } })).data?.items ?? [] });

  const [ov, setOv] = React.useState<Overview | null>(null);
  const [stages, setStages] = React.useState<StageDraft[]>([]);
  const [up, setUp] = React.useState<Dep[]>([]);
  const [down, setDown] = React.useState<Dep[]>([]);
  const [preview, setPreview] = React.useState("");
  const [msg, setMsg] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const seeded = React.useRef(false);

  React.useEffect(() => {
    if (!doc || seeded.current) return;
    seeded.current = true;
    setOv(overviewOf(doc));
    setStages(stagesOf(doc));
    setUp(doc.upstream.map((d) => ({ id: d.pipeline_id, type: d.dependency_type })));
    setDown(doc.downstream.map((d) => ({ id: d.pipeline_id, type: d.dependency_type })));
    setPreview(doc.rendered_md);
  }, [doc]);

  if (!doc || !ov) return <p className="text-muted">Loading…</p>;
  const set = (k: keyof Omit<Overview, "extra">) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setOv({ ...ov, [k]: e.target.value });

  async function save() {
    setMsg("");
    const names = stages.map((s) => s.name.trim());
    if (names.some((n) => !n)) return setMsg("Every stage needs a name.");
    if (new Set(names.map((n) => n.toLowerCase())).size !== names.length) return setMsg("Stage names must be different from each other.");
    setSaving(true);
    const nameOf = new Map(stages.map((s) => [s.key, s.name.trim()]));
    const flow = await api.PUT("/api/v1/pipelines/{ref}/flow", {
      params: { path: { ref: slug } },
      body: {
        stages: stages.map((s) => ({
          id: s.id ?? null, name: s.name.trim(), stage_type: s.stage_type, description: s.description || null, technology: s.technology || null,
          orchestrator_task_id: s.orchestrator_task_id || null, owner_user_id: s.owner_user_id || null,
          expected_runtime_s: s.runtime_min === "" ? null : Math.round(Number(s.runtime_min) * 60), retry_policy: s.retry_policy || null,
          failure_handling: s.failure_handling || null, runbook: s.runbook || null, quality_checks: s.quality_checks.filter((q) => q.name.trim()),
          input_asset_ids: s.inputs, output_asset_ids: s.outputs, canvas_x: s.canvas_x, canvas_y: s.canvas_y,
        })),
        edges: stages.flatMap((s) => s.after.filter((k) => nameOf.has(k)).map((k) => ({ from: nameOf.get(k)!, to: s.name.trim() }))),
      },
    });
    if (!flow.data) {
      setSaving(false);
      return setMsg(((flow.error as { detail?: string })?.detail) ?? "Could not save the flow.");
    }
    const patch = await api.PUT("/api/v1/pipelines/{ref}/doc", {
      params: { path: { ref: slug }, header: { "if-match": `"${flow.data.version}"` } },
      body: {
        purpose: ov!.purpose || null, business_owner: ov!.business_owner || null, sla_ready_by: ov!.sla_ready_by || null,
        sla_timezone: ov!.sla_timezone || null, consumers: ov!.consumers || null, monitoring_notes: ov!.monitoring_notes || null,
        escalation: ov!.escalation || null, secrets_used: ov!.secrets_used || null, review_interval_days: Number(ov!.review_interval_days) || 90,
        extra_sections: ov!.extra.filter((x) => x.title.trim()),
      },
    });
    if (!patch.data) {
      setSaving(false);
      return setMsg(((patch.error as { detail?: string })?.detail) ?? "Could not save the doc.");
    }
    const deps = await api.PUT("/api/v1/pipelines/{ref}/dependencies", {
      params: { path: { ref: slug } },
      body: { upstream: up.map((d) => ({ pipeline_id: d.id, dependency_type: d.type })), downstream: down.map((d) => ({ pipeline_id: d.id, dependency_type: d.type })) },
    });
    setSaving(false);
    if (!deps.data) return setMsg(((deps.error as { detail?: string })?.detail) ?? "Could not save the dependencies.");
    setPreview(deps.data.rendered_md);
    setStages(stagesOf(deps.data));
    qc.setQueryData(["doc", slug], deps.data);
    setMsg("Saved.");
  }

  const depList = (label: string, value: Dep[], onChange: (v: Dep[]) => void) => (
    <fieldset className="grid gap-2">
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        {pipelines.data?.filter((p) => p.slug !== slug).map((p) => (
          <label key={p.id} className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4" checked={value.some((d) => d.id === p.id)} onChange={(e) => onChange(e.target.checked ? [...value, { id: p.id, type: "data" }] : value.filter((d) => d.id !== p.id))} />
            {p.name}
          </label>
        ))}
      </div>
    </fieldset>
  );

  return (
    <>
      <p className="mb-4 text-sm"><Link href={`/pipelines/${slug}/doc`} className="link">Flow doc</Link></p>
      <div className="mb-8 flex flex-wrap items-center gap-4">
        <h1 className="text-4xl">Edit flow doc</h1>
        <Button onClick={save} disabled={saving}>{saving ? "Saving…" : "Save changes"}</Button>
        <p role="status" className={msg === "Saved." ? "text-sm text-ok" : "text-sm text-sev1"}>{msg}</p>
      </div>

      <div className="grid gap-10 xl:grid-cols-2">
        <div className="grid min-w-0 content-start gap-10">
          <section aria-labelledby="ov" className="grid gap-4">
            <h2 id="ov" className="text-2xl">Overview</h2>
            <Textarea label="Purpose" rows={4} value={ov.purpose} onChange={set("purpose")} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Business owner" value={ov.business_owner} onChange={set("business_owner")} />
              <Field label="Review every (days)" type="number" min={7} max={730} value={ov.review_interval_days} onChange={set("review_interval_days")} />
              <Field label="Data ready by" type="time" value={ov.sla_ready_by} onChange={set("sla_ready_by")} />
              <Field label="SLA timezone" placeholder="Asia/Kathmandu" value={ov.sla_timezone} onChange={set("sla_timezone")} />
            </div>
            <Textarea label="Consumers (dashboards, teams)" rows={2} value={ov.consumers} onChange={set("consumers")} />
            <Textarea label="Data quality and monitoring" rows={3} value={ov.monitoring_notes} onChange={set("monitoring_notes")} />
            <Textarea label="Escalation contacts" rows={2} value={ov.escalation} onChange={set("escalation")} />
            <Field label="Secrets used (names only, never values)" value={ov.secrets_used} onChange={set("secrets_used")} />
          </section>

          <section aria-labelledby="fl" className="grid gap-4">
            <h2 id="fl" className="text-2xl">Stages</h2>
            {stages.map((s, i) => (
              <StageEditor
                key={s.key} stage={s} index={i} count={stages.length} others={stages.filter((o) => o.key !== s.key)}
                assets={assets.data ?? []} users={users.data ?? []}
                onChange={(n) => setStages(stages.map((x) => (x.key === s.key ? n : x)))}
                onMove={(dir) => { const c = [...stages]; [c[i], c[i + dir]] = [c[i + dir], c[i]]; setStages(c); }}
                onRemove={() => setStages(stages.filter((x) => x.key !== s.key).map((x) => ({ ...x, after: x.after.filter((k) => k !== s.key) })))}
              />
            ))}
            <div><Button type="button" variant="secondary" onClick={() => setStages([...stages, blankStage()])}>Add stage</Button></div>
          </section>

          <section aria-labelledby="dp" className="grid gap-4">
            <h2 id="dp" className="text-2xl">Dependencies</h2>
            {depList("Waits for these pipelines", up, setUp)}
            {depList("These pipelines wait for this one", down, setDown)}
          </section>

          <section aria-labelledby="ex" className="grid gap-4">
            <h2 id="ex" className="text-2xl">Extra sections</h2>
            {ov.extra.map((x, i) => (
              <div key={i} className="grid gap-2 border border-line p-3">
                <Field label="Title" value={x.title} onChange={(e) => setOv({ ...ov, extra: ov.extra.map((y, j) => (j === i ? { ...y, title: e.target.value } : y)) })} />
                <Textarea label="Body (markdown)" rows={3} value={x.body} onChange={(e) => setOv({ ...ov, extra: ov.extra.map((y, j) => (j === i ? { ...y, body: e.target.value } : y)) })} />
                <div><Button type="button" size="sm" variant="secondary" onClick={() => setOv({ ...ov, extra: ov.extra.filter((_, j) => j !== i) })}>Remove section</Button></div>
              </div>
            ))}
            <div><Button type="button" variant="secondary" onClick={() => setOv({ ...ov, extra: [...ov.extra, { title: "", body: "" }] })}>Add section</Button></div>
          </section>
        </div>

        <aside aria-label="Preview" className="min-w-0">
          <div className="sticky top-24 max-h-[calc(100vh-8rem)] overflow-auto border border-line p-5">
            <p className="mb-4 text-sm text-muted">Preview of the last save</p>
            <DocMarkdown>{preview}</DocMarkdown>
          </div>
        </aside>
      </div>
    </>
  );
}
