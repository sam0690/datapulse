"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { api } from "@/lib/api/client";
import type { Incident } from "@/lib/api/types";

export type Problem = { detail?: string; errors?: { loc: (string | number)[]; msg: string }[] } | undefined;
export type Result = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

export function useIncident(key: string) {
  return useQuery({
    queryKey: ["incident", key],
    queryFn: async () => {
      const r = await api.GET("/api/v1/incidents/{key}", { params: { path: { key } } });
      if (r.response.status === 404) return null;
      if (!r.data) throw new Error("Could not load the incident");
      return r.data;
    },
  });
}

/* Turns a failed response into text for the user and per-field messages from problem+json. */
export function toFailure(status: number, problem: Problem): Result & { ok: false } {
  const fields: Record<string, string> = {};
  for (const e of problem?.errors ?? []) fields[String(e.loc[e.loc.length - 1])] = e.msg;
  const message =
    status === 409
      ? (problem?.detail ?? "Someone changed this incident. Reload and try again.")
      : status === 403
        ? "Your role cannot do that."
        : status === 428
          ? "Reload the page and try again."
          : (problem?.detail ?? "Could not save. Check the fields and try again.");
  return { ok: false, message, fields };
}

/* Shared writers: always send If-Match, put the answer in the cache, refresh what depends on it. */
export function useIncidentActions(inc: Incident) {
  const qc = useQueryClient();
  const key = inc.key;
  const after = React.useCallback(
    (data: Incident) => {
      qc.setQueryData(["incident", key], data);
      void qc.invalidateQueries({ queryKey: ["incident-timeline", key] });
      void qc.invalidateQueries({ queryKey: ["incident-links", key] });
      void qc.invalidateQueries({ queryKey: ["incidents"] });
    },
    [qc, key],
  );
  const stale = React.useCallback(() => void qc.invalidateQueries({ queryKey: ["incident", key] }), [qc, key]);
  const ifMatch = { "if-match": `"${inc.version}"` };

  return {
    async patch(body: Record<string, unknown>): Promise<Result> {
      const r = await api.PATCH("/api/v1/incidents/{key}", {
        params: { path: { key }, header: ifMatch },
        body,
      });
      if (r.data) return after(r.data), { ok: true };
      if (r.response.status === 409) stale();
      return toFailure(r.response.status, r.error as Problem);
    },
    async transition(to_status: Incident["status"], fields: Record<string, unknown> = {}): Promise<Result> {
      const r = await api.POST("/api/v1/incidents/{key}/transition", {
        params: { path: { key }, header: ifMatch },
        body: { to_status, ...fields },
      });
      if (r.data) return after(r.data), { ok: true };
      if (r.response.status === 409) stale();
      return toFailure(r.response.status, r.error as Problem);
    },
    async reuseFix(overwrite: boolean): Promise<Result> {
      const r = await api.POST("/api/v1/incidents/{key}/reuse-fix", {
        params: { path: { key }, header: ifMatch },
        body: { overwrite },
      });
      if (r.data) return after(r.data), { ok: true };
      return toFailure(r.response.status, r.error as Problem);
    },
  };
}
