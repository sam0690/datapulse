"use client";

import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";

const safe = (n: string | null) => (n && n.startsWith("/") && !n.startsWith("//") ? n : "/");

function Refresh() {
  const router = useRouter();
  const next = safe(useSearchParams().get("next"));
  React.useEffect(() => {
    fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" })
      .then((r) => (r.ok ? router.replace(next) : router.replace(`/login?next=${encodeURIComponent(next)}`)))
      .catch(() => router.replace("/login"));
  }, [next, router]);
  return (
    <p role="status" className="wrap pt-24 text-muted">
      Restoring your session…
    </p>
  );
}

export default function RefreshPage() {
  return (
    <React.Suspense>
      <Refresh />
    </React.Suspense>
  );
}
