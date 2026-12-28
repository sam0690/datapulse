"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { queryKeys } from "@/lib/api/query-keys";
import type { Incident, IncidentStatus, Schemas, Severity } from "@/lib/api/types";
import { OPEN_STATES } from "@/lib/incidents";

import { incidentService } from "./service";

const keys = queryKeys.incidents;

export type Problem = { detail?: string; errors?: { loc: (string | number)[]; msg: string }[] } | undefined;
export type Result = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

export function useIncident(key: string) {
  return useQuery({
    queryKey: keys.detail(key),
    queryFn: async () => {
      const r = await incidentService.get(key);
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
      qc.setQueryData(keys.detail(key), data);
      void qc.invalidateQueries({ queryKey: keys.timeline(key) });
      void qc.invalidateQueries({ queryKey: keys.links(key) });
      void qc.invalidateQueries({ queryKey: keys.all });
    },
    [qc, key],
  );
  const stale = React.useCallback(() => void qc.invalidateQueries({ queryKey: keys.detail(key) }), [qc, key]);

  return {
    async patch(body: Record<string, unknown>): Promise<Result> {
      const r = await incidentService.update(key, inc.version, body);
      if (r.data) return after(r.data), { ok: true };
      if (r.response.status === 409) stale();
      return toFailure(r.response.status, r.error as Problem);
    },
    async transition(to_status: Incident["status"], fields: Record<string, unknown> = {}): Promise<Result> {
      const r = await incidentService.transition(key, inc.version, { to_status, ...fields });
      if (r.data) return after(r.data), { ok: true };
      if (r.response.status === 409) stale();
      return toFailure(r.response.status, r.error as Problem);
    },
    async reuseFix(overwrite: boolean): Promise<Result> {
      const r = await incidentService.reuseFix(key, inc.version, overwrite);
      if (r.data) return after(r.data), { ok: true };
      return toFailure(r.response.status, r.error as Problem);
    },
  };
}

type ListFilters = {
  q: string;
  status: "" | "active" | IncidentStatus;
  severity: "" | Severity;
  pipelineId: string;
  mine: boolean;
  sort: "newest" | "oldest" | "severity" | "relevance";
};

export const useIncidentList = ({ q, status, severity, pipelineId, mine, sort }: ListFilters, myId: string) =>
  useInfiniteQuery({
    queryKey: keys.list(q, status, severity, pipelineId, mine, sort),
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await incidentService.list({
        q: q || undefined,
        status: status === "active" ? OPEN_STATES : status ? [status] : undefined,
        severity: severity ? [severity] : undefined,
        pipeline_id: pipelineId || undefined,
        assignee_id: mine ? myId : undefined,
        sort: q || sort !== "relevance" ? sort : "newest",
        limit: 50,
        cursor: pageParam,
      });
      if (!r.data) throw new Error("Could not load incidents");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });

export const useSimilarIncidents = (pipelineId: string, error: string, title: string, enabled: boolean) =>
  useQuery({
    queryKey: keys.similar(pipelineId, error, title),
    enabled,
    staleTime: 60_000,
    placeholderData: (prev) => prev,
    queryFn: async () => {
      const r = await incidentService.similar({ pipeline_id: pipelineId, error_message: error, title: title || null });
      if (!r.data) throw new Error("similar failed");
      return r.data;
    },
  });

export function useCreateIncident() {
  const qc = useQueryClient();
  return async (body: Schemas["IncidentCreate"], idempotencyKey: string) => {
    const r = await incidentService.create(body, idempotencyKey);
    if (r.data) await qc.invalidateQueries({ queryKey: keys.all });
    return r;
  };
}

export function useDeleteIncident(key: string) {
  const qc = useQueryClient();
  return {
    remove: () => incidentService.remove(key),
    // not this incident's own queries: its page is still on screen and would flash "not found"
    refreshAfterRemove: () => void qc.invalidateQueries({ predicate: (q) => q.queryKey[1] !== key }),
  };
}

export function useWatchIncident(key: string, watching: boolean) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (watching ? incidentService.unwatch(key) : incidentService.watch(key)),
    onSuccess: () => void qc.invalidateQueries({ queryKey: keys.detail(key) }),
  });
}

/* Timeline and comments */

export const useIncidentTimeline = (key: string) =>
  useQuery({ queryKey: keys.timeline(key), queryFn: async () => (await incidentService.timeline(key)).data ?? [] });

export function useIncidentComments(key: string) {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: keys.timeline(key) });
  const add = useMutation({
    mutationFn: async (body: string) => incidentService.addComment(key, body),
    onSuccess: (r) => {
      if (r.response.ok) refresh();
    },
  });
  const remove = useMutation({ mutationFn: async (id: string) => incidentService.removeComment(key, id), onSuccess: refresh });
  return { add, remove };
}

/* Links, recurrence family, follow-up tasks */

export const useIncidentLinks = (key: string) =>
  useQuery({ queryKey: keys.links(key), queryFn: async () => (await incidentService.links(key)).data ?? [] });

export const useIncidentFamily = (inc: Incident) =>
  useQuery({ queryKey: keys.family(inc.key, inc.recurrence_count), queryFn: async () => (await incidentService.family(inc.key)).data });

export const useIncidentTasks = (key: string) =>
  useQuery({ queryKey: keys.tasks(key), queryFn: async () => (await incidentService.tasks(key)).data ?? [] });

export function useIncidentLinking(key: string) {
  const qc = useQueryClient();
  const refresh = () => {
    for (const queryKey of [keys.detail(key), keys.links(key), keys.family(key), keys.timeline(key), keys.all]) void qc.invalidateQueries({ queryKey });
  };
  const add = useMutation({
    mutationFn: async (body: Parameters<typeof incidentService.addLink>[1]) => incidentService.addLink(key, body),
    onSuccess: (r) => {
      if (r.response.ok) refresh();
    },
  });
  const remove = useMutation({ mutationFn: async (id: string) => incidentService.removeLink(key, id), onSuccess: refresh });
  return { add, remove };
}

export function useFollowUpTask(key: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (title: string | null) => incidentService.addFollowUpTask(key, title),
    onSuccess: (r) => {
      if (!r.response.ok) return;
      void qc.invalidateQueries({ queryKey: keys.tasks(key) });
      void qc.invalidateQueries({ queryKey: queryKeys.board.all });
    },
  });
}

/* Open incidents assigned to me. */
export const useMyIncidents = (myId: string) =>
  useQuery({ queryKey: keys.mine, queryFn: async () => (await incidentService.list({ assignee_id: myId, status: OPEN_STATES, limit: 100 })).data?.items ?? [] });
