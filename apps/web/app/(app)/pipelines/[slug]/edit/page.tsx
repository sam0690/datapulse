"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { api } from "@/lib/api/client";

import { PipelineForm } from "../../pipeline-form";

export default function EditPipeline() {
  const { slug } = useParams<{ slug: string }>();
  const { data, isPending } = useQuery({
    queryKey: ["pipeline", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}", { params: { path: { ref: slug } } })).data,
  });
  if (isPending) return <p className="text-muted">Loading…</p>;
  if (!data) return <p>Pipeline not found.</p>;
  return (
    <>
      <h1 className="mb-12 text-4xl">Edit {data.name}</h1>
      <PipelineForm pipeline={data} />
    </>
  );
}
