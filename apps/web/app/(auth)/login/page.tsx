import { Suspense } from "react";

import { Mark } from "@/components/shell/mark";

import { LoginForm } from "@/features/auth/components/login-form";
import { SimilarPreview } from "@/features/auth/components/similar-preview";

export const metadata = { title: "Sign in: DataPulse" };

export default function LoginPage() {
  return (
    <main id="top" className="wrap grid min-h-screen items-center gap-16 py-16 lg:grid-cols-2">
      <section className="mx-auto w-full max-w-[420px] lg:mx-0">
        <p className="mb-8 flex items-center gap-2 text-xl font-medium tracking-tight">
          <Mark /> DataPulse
        </p>
        <h1 className="text-4xl lg:text-5xl">Find how it was fixed last time.</h1>
        <p className="mb-12 mt-4 text-lg text-ink/80">
          The data monitoring team&apos;s workspace for pipeline incidents, tasks, shift handover and
          pipeline docs.
        </p>
        <Suspense>
          <LoginForm />
        </Suspense>
      </section>
      <SimilarPreview />
    </main>
  );
}
