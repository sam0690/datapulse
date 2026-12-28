"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { useTeams } from "@/features/teams/hooks";
import type { Pipeline } from "@/lib/api/types";

import { usePipelineActions } from "../hooks";

const schema = z.object({
  name: z.string().trim().min(1, "Write the pipeline's name").max(200),
  description: z.string(),
  orchestrator: z.string(),
  external_id: z.string(),
  source_system: z.string(),
  target_system: z.string(),
  schedule: z.string(),
  expected_duration: z.string().max(200),
  sla: z.string().max(200),
  criticality: z.enum(["P0", "P1", "P2", "P3", "P4"]),
  tags: z.string(),
  owner_team_id: z.string(),
  owner: z.string().max(200),
});
type Values = z.infer<typeof schema>;

const blank = (s: string) => (s.trim() === "" ? null : s.trim());

function toValues(p?: Pipeline): Values {
  return {
    name: p?.name ?? "",
    description: p?.description ?? "",
    orchestrator: p?.orchestrator ?? "",
    external_id: p?.external_id ?? "",
    source_system: p?.source_system ?? "",
    target_system: p?.target_system ?? "",
    schedule: p?.schedule ?? "",
    expected_duration: p?.expected_duration ?? "",
    sla: p?.sla ?? "",
    criticality: (p?.criticality as Values["criticality"]) ?? "P3",
    tags: (p?.tags ?? []).join(", "),
    owner_team_id: p?.owner_team_id ?? "",
    owner: p?.owner ?? "",
  };
}

export function PipelineForm({ pipeline }: { pipeline?: Pipeline }) {
  const router = useRouter();
  const actions = usePipelineActions();
  const [status, setStatus] = React.useState("");
  const teams = useTeams();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(pipeline) });

  async function onSubmit(v: Values) {
    setStatus("");
    const body = {
      name: v.name.trim(),
      description: blank(v.description),
      orchestrator: blank(v.orchestrator),
      external_id: blank(v.external_id),
      source_system: blank(v.source_system),
      target_system: blank(v.target_system),
      schedule: blank(v.schedule),
      expected_duration: blank(v.expected_duration),
      sla: blank(v.sla),
      criticality: v.criticality,
      tags: v.tags.split(",").map((t) => t.trim()).filter(Boolean),
      owner_team_id: blank(v.owner_team_id),
      owner: blank(v.owner),
    };
    const res = await actions.save(body, pipeline);
    if (res.data) {
      router.push(`/pipelines/${res.data.slug}`);
      return;
    }
    const code = res.response.status;
    setStatus(
      code === 409
        ? pipeline
          ? "Someone else changed this pipeline. Reload the page and try again."
          : "A pipeline with this name, or this orchestrator and external id, already exists."
        : code === 403
          ? "Your role cannot save pipelines."
          : "Could not save. Check the fields and try again.",
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid max-w-3xl gap-6 md:grid-cols-2">
      <div className="md:col-span-2">
        <Field label="Name" error={errors.name?.message} {...register("name")} />
      </div>
      <div className="md:col-span-2">
        <label htmlFor="description" className="text-sm font-medium">
          Description
        </label>
        <textarea
          id="description"
          rows={3}
          className="mt-1.5 w-full rounded-sm border border-ink/30 bg-bg p-4 text-base hover:border-ink"
          {...register("description")}
        />
      </div>
      <Select label="Criticality" {...register("criticality")}>
        {["P0", "P1", "P2", "P3", "P4"].map((c) => (
          <option key={c}>{c}</option>
        ))}
      </Select>
      <Field label="Schedule (cron or words)" {...register("schedule")} />
      <Field label="Expected duration (e.g. 30 min)" {...register("expected_duration")} />
      <Field label="SLA (e.g. ready by 5:30 AM)" {...register("sla")} />
      <Field label="Orchestrator (Airflow, dbt, ADF…)" {...register("orchestrator")} />
      <Field label="External id (e.g. Airflow DAG id)" {...register("external_id")} />
      <Field label="Source system" {...register("source_system")} />
      <Field label="Target system" {...register("target_system")} />
      <Select label="Owner team" {...register("owner_team_id")}>
        <option value="">None</option>
        {teams.data?.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
          </option>
        ))}
      </Select>
      <Field label="Owner (name or email)" {...register("owner")} />
      <div className="md:col-span-2">
        <Field label="Tags (comma separated)" {...register("tags")} />
      </div>
      <div className="flex items-center gap-4 md:col-span-2">
        <Button type="submit" disabled={isSubmitting}>
          {pipeline ? "Save changes" : "Create pipeline"}
        </Button>
        <Button type="button" variant="secondary" onClick={() => router.back()}>
          Cancel
        </Button>
        <p role="status" className="text-sm text-sev1">
          {isSubmitting ? "Saving…" : status}
        </p>
      </div>
    </form>
  );
}
