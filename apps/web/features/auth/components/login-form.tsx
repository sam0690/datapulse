"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";

import { authService } from "../service";

const ERRORS: Record<number, string> = {
  401: "Username or password is wrong. Try again.",
  429: "Too many attempts. Try again in 15 minutes, or sign in with your email.",
  503: "The roster app is not answering. Sign in with your email instead.",
};

const schema = z.object({
  login: z.string().trim().min(1, "Write your username or email"),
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
    const r = await authService.login(v.login, v.password).catch(() => null);
    if (r?.ok) {
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
      return;
    }
    setStatus((r && ERRORS[r.status]) ?? "Could not reach the server. Try again.");
    setFocus("password");
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-6">
      <Field
        label="Username or email"
        type="text"
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        error={errors.login?.message}
        {...register("login")}
      />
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
