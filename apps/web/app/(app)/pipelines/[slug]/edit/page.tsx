"use client";

import { useParams } from "next/navigation";

import { PipelineForm } from "@/features/pipelines/components/pipeline-form";
import { usePipeline } from "@/features/pipelines/hooks";

export default function EditPipeline() {
  const { slug } = useParams<{ slug: string }>();
  const { data, isPending } = usePipeline(slug);
  if (isPending) return <p className="text-muted">Loading…</p>;
  if (!data) return <p>Pipeline not found.</p>;
  return (
    <>
      <h1 className="mb-12 text-4xl">Edit {data.name}</h1>
      <PipelineForm pipeline={data} />
    </>
  );
}
