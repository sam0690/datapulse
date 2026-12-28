import { PipelineForm } from "@/features/pipelines/components/pipeline-form";

export const metadata = { title: "New pipeline: DataPulse" };

export default function NewPipeline() {
  return (
    <>
      <h1 className="mb-12 text-4xl">New pipeline</h1>
      <PipelineForm />
    </>
  );
}
