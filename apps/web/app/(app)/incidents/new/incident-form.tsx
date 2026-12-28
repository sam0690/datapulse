"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { FileQueue, useFileQueue } from "@/components/incidents/file-queue";
import { useStages } from "@/features/docs/hooks";
import { SEVERITIES, SEVERITY_LABEL, localInputValue } from "@/lib/incidents";

import { PipelinePicker, type PickedPipeline } from "@/features/pipelines/components/pipeline-picker";
import { SimilarPanel, type Picked } from "./similar-panel";

const schema = z.object({
  pipeline_id: z.string().min(1, "Pick the pipeline that failed"),
  title: z.string().max(300),
  failed_at: z.string().min(1, "Write when it failed"),
  severity: z.enum(["sev1", "sev2", "sev3", "sev4"]),
  error_message: z.string().trim().min(1, "Paste the error message"),
  environment: z.enum(["prod", "staging", "dev"]),
  run_id: z.string(),
  run_url: z.string(),
  affected_assets: z.string(),
  impact: z.string(),
  assignee_id: z.string(),
  stage_id: z.string(),
  tags: z.string(),
});
type Values = z.infer<typeof schema>;

const list = (s: string) => s.split(",").map((t) => t.trim()).filter(Boolean);
const blank = (s: string) => (s.trim() === "" ? null : s.trim());

export function IncidentForm() {
  const router = useRouter();
  const qc = useQueryClient();
  const params = useSearchParams(); // "Log again" prefill from an earlier incident
  const [status, setStatus] = React.useState("");
  const idem = React.useRef(crypto.randomUUID()); // a double click must not log twice
  const [picked, setPicked] = React.useState<Picked>(null);
  // Files ride along: the incident is created first (it needs an id), then each file goes straight to storage.
  const files = useFileQueue();
  const [created, setCreated] = React.useState<string | null>(null); // key, once the incident exists

  const prefillId = params.get("pipeline_id") ?? "";
  const prefill = useQuery({
    queryKey: ["pipelines", "prefill", prefillId],
    enabled: !!prefillId,
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}", { params: { path: { ref: prefillId } } })).data ?? null,
  });
  const [chosen, setChosen] = React.useState<PickedPipeline | null>(null);
  const users = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.GET("/api/v1/users", { params: { query: { limit: 200 } } })).data ?? [],
  });

  const {
    control,
    register,
    handleSubmit,
    getValues,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      pipeline_id: prefillId,
      stage_id: "",
      title: params.get("title") ?? "",
      failed_at: localInputValue(),
      severity: (params.get("severity") as Values["severity"]) ?? "sev3",
      error_message: params.get("error_message") ?? "",
      environment: "prod",
      run_id: "",
      run_url: "",
      affected_assets: "",
      impact: "",
      assignee_id: "",
      tags: "",
    },
  });

  const pipelineId = watch("pipeline_id");
  const pipeline = pipelineId ? (chosen ?? prefill.data ?? null) : null;

  /* Title is optional: derive it from the pipeline and the first line of the error. */
  const suggestTitle = () => {
    const v = getValues();
    if (v.title.trim() || !v.error_message.trim()) return;
    const name = pipeline?.name;
    const first = v.error_message.trim().split("\n")[0].slice(0, 120);
    setValue("title", name ? `${name}: ${first}` : first);
  };
  const sev = watch("severity");
  const stages = useStages(pipelineId || undefined);
  const errorText = watch("error_message");
  const titleText = watch("title");

  async function onSubmit(v: Values) {
    setStatus("");
    if (created) {
      // The incident exists; this is "Retry uploads".
      const id = (await api.GET("/api/v1/incidents/{key}", { params: { path: { key: created } } })).data?.id;
      if (id && (await files.send(id))) router.push(`/incidents/${created}`);
      return;
    }
    const name = pipeline?.name;
    const title = v.title.trim() || `${name ?? "Pipeline"}: ${v.error_message.trim().split("\n")[0].slice(0, 120)}`;
    const res = await api.POST("/api/v1/incidents", {
      headers: { "Idempotency-Key": idem.current },
      body: {
        pipeline_id: v.pipeline_id,
        title,
        failed_at: new Date(v.failed_at).toISOString(),
        severity: v.severity,
        error_message: v.error_message.trim(),
        environment: v.environment,
        run_id: blank(v.run_id),
        run_url: blank(v.run_url),
        affected_assets: list(v.affected_assets),
        impact: blank(v.impact),
        assignee_id: blank(v.assignee_id),
        stage_id: blank(v.stage_id),
        tags: list(v.tags),
        recurrence_of: picked?.key ?? null,
        recurrence_score: picked?.score ?? null,
      },
    });
    if (res.data) {
      await qc.invalidateQueries({ queryKey: ["incidents"] });
      setCreated(res.data.key);
      if (await files.send(res.data.id)) router.push(`/incidents/${res.data.key}`);
      else setStatus(`${res.data.key} is logged, but some files did not upload.`);
      return;
    }
    const code = res.response.status;
    setStatus(
      code === 422
        ? "Some fields need fixing: a future time, an archived pipeline, or an unknown user."
        : code === 403
          ? "Your role cannot log incidents."
          : "Could not log the incident. Try again.",
    );
    idem.current = crypto.randomUUID();
  }

  return (
    <div className="grid items-start gap-12 lg:grid-cols-[minmax(0,1fr)_420px]">
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid max-w-3xl gap-6 md:grid-cols-2">
      <div className="md:col-span-2">
        <Controller
          control={control}
          name="pipeline_id"
          render={({ field }) => (
            <PipelinePicker
              ref={field.ref}
              value={pipeline}
              error={errors.pipeline_id?.message}
              onChange={(p) => {
                setChosen(p);
                field.onChange(p?.id ?? "");
                setValue("stage_id", ""); // stages belong to one pipeline
              }}
            />
          )}
        />
      </div>
      {(stages.data?.length ?? 0) > 0 && (
        <div className="md:col-span-2">
          <Select label="Failed stage (optional)" {...register("stage_id")}>
            <option value="">Not sure</option>
            {stages.data?.map((st) => <option key={st.id} value={st.id}>{st.name}</option>)}
          </Select>
        </div>
      )}
      <div className="md:col-span-2">
        <Textarea
          label="Error message"
          rows={5}
          className="font-mono text-sm"
          error={errors.error_message?.message}
          {...register("error_message", { onBlur: suggestTitle })}
        />
      </div>
      <Field label="Failed at" type="datetime-local" error={errors.failed_at?.message} {...register("failed_at")} />
      <Select label="Severity" {...register("severity")}>
        {SEVERITIES.map((s) => (
          <option key={s} value={s}>
            {SEVERITY_LABEL[s]}
          </option>
        ))}
      </Select>
      <p className="text-sm text-muted md:col-span-2">
        {sev === "sev1" && "Sev 1: acknowledge within 15 min, resolve within 4 h."}
        {sev === "sev2" && "Sev 2: acknowledge within 30 min, resolve within 8 h."}
        {sev === "sev3" && "Sev 3: acknowledge within 2 h, resolve within 2 days."}
        {sev === "sev4" && "Sev 4: best effort."}
      </p>
      <div className="md:col-span-2">
        <Field label="Title (optional, filled from the error if empty)" {...register("title")} />
      </div>

      <details className="md:col-span-2">
        <summary className="cursor-pointer text-sm font-medium">More details</summary>
        <div className="mt-6 grid gap-6 md:grid-cols-2">
          <Select label="Environment" {...register("environment")}>
            <option value="prod">Production</option>
            <option value="staging">Staging</option>
            <option value="dev">Development</option>
          </Select>
          <Select label="Assign to" {...register("assignee_id")}>
            <option value="">Unassigned</option>
            {users.data?.filter((u) => u.is_active).map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name}
              </option>
            ))}
          </Select>
          <Field label="Run id" {...register("run_id")} />
          <Field label="Job or run URL" type="url" {...register("run_url")} />
          <div className="md:col-span-2">
            <Field label="Affected tables or datasets (comma separated)" {...register("affected_assets")} />
          </div>
          <div className="md:col-span-2">
            <Textarea label="Impact" rows={3} {...register("impact")} />
          </div>
          <div className="md:col-span-2">
            <Field label="Tags (comma separated)" {...register("tags")} />
          </div>
        </div>
      </details>

      <div className="md:col-span-2">
        <FileQueue q={files} locked={!!created} />
      </div>
      <div className="flex items-center gap-4 md:col-span-2">
        <Button type="submit" disabled={isSubmitting}>
          {created ? "Retry uploads" : "Log incident"}
        </Button>
        {created && (
          <Button type="button" variant="secondary" onClick={() => router.push(`/incidents/${created}`)}>
            Open {created} anyway
          </Button>
        )}
        {!created && (
          <Button type="button" variant="secondary" onClick={() => router.back()}>
            Cancel
          </Button>
        )}
        <p role="status" className="text-sm text-sev1">
          {isSubmitting ? "Logging…" : status}
        </p>
      </div>
      {picked && (
        <p className="text-sm md:col-span-2">
          This incident will be linked as a recurrence of <b className="font-mono">{picked.key}</b>.
        </p>
      )}
    </form>
    <SimilarPanel pipelineId={pipelineId} error={errorText} title={titleText} picked={picked} onPick={setPicked} />
    </div>
  );
}
