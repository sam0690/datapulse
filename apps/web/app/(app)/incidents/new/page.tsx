import { Suspense } from "react";

import { IncidentForm } from "@/features/incidents/components/incident-form";

export const metadata = { title: "Log incident: DataPulse" };

export default function NewIncident() {
  return (
    <>
      <h1 className="mb-12 text-4xl">Log incident</h1>
      <Suspense>
        <IncidentForm />
      </Suspense>
    </>
  );
}
