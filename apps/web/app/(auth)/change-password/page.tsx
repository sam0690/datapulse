"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { Mark } from "@/components/shell/mark";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { api } from "@/lib/api/client";

export default function ChangePasswordPage() {
  const router = useRouter();
  const [v, setV] = React.useState({ current: "", next: "", again: "" });
  const [msg, setMsg] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (v.next !== v.again) return setMsg("The two new passwords are not the same.");
    setBusy(true);
    const r = await api.POST("/api/v1/auth/password", { body: { current_password: v.current, new_password: v.next } });
    setBusy(false);
    if (r.response.ok) {
      router.replace("/dashboard");
      router.refresh();
    } else if (r.response.status === 401) router.replace("/login");
    else setMsg("Check the current password. The new one needs 12 characters or more and must be different.");
  }

  async function signOut() {
    await fetch("/api/v1/auth/logout", { method: "POST", credentials: "include" });
    router.replace("/login");
    router.refresh();
  }

  return (
    <main id="top" className="wrap grid min-h-screen place-items-center py-16">
      <form onSubmit={submit} className="grid w-full max-w-[420px] gap-4">
        <p className="flex items-center gap-2 text-xl font-medium tracking-tight">
          <Mark /> DataPulse
        </p>
        <h1 className="text-4xl">Change your password</h1>
        <Field label="Current password" type="password" autoComplete="current-password" required value={v.current} onChange={set("current")} />
        <Field label="New password (12 characters or more)" type="password" autoComplete="new-password" required minLength={12} value={v.next} onChange={set("next")} />
        <Field label="New password again" type="password" autoComplete="new-password" required minLength={12} value={v.again} onChange={set("again")} />
        <p role="status" className="min-h-6 text-sm text-sev1">{msg}</p>
        <Button type="submit" disabled={busy}>Change password</Button>
        <p className="flex justify-between text-sm">
          <Link href="/dashboard" className="underline">Back to dashboard</Link>
          <button type="button" onClick={() => void signOut()} className="underline">Sign out</button>
        </p>
      </form>
    </main>
  );
}
