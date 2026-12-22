"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";

const schema = z.object({
  email: z.string().min(1, "Write your work email address").email("Write an email address with an @"),
  password: z.string().min(1, "Write your password"),
});
type Values = z.infer<typeof schema>;

export function LoginForm() {
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [status, setStatus] = React.useState("");
  const {
    register,
    handleSubmit,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), shouldFocusError: true });

  async function onSubmit(v: Values) {
    setStatus("");
    const r = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify(v),
    }).catch(() => null);
    if (r?.ok) {
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
      router.refresh();
      return;
    }
    setStatus(r?.status === 401 ? "Email or password is wrong. Try again." : "Could not reach the server. Try again.");
    setFocus("password");
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-6">
      <Field label="Work email" type="email" autoComplete="email" error={errors.email?.message} {...register("email")} />
      <Field
        label="Password"
        type="password"
        autoComplete="current-password"
        error={errors.password?.message}
        {...register("password")}
      />
      <Button type="submit" disabled={isSubmitting} className="w-full">
        Sign in
      </Button>
      <p role="status" className="min-h-6 text-sm text-sev1">
        {isSubmitting ? "Signing in…" : status}
      </p>
    </form>
  );
}
