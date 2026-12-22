"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Markdown } from "@/components/ui/markdown";
import { StatusPill } from "@/components/ui/pills";
import { api } from "@/lib/api/client";
import type { SimilarIncident } from "@/lib/api/types";
import { useDebounced } from "@/lib/hooks";
import { FIX_LABEL } from "@/lib/incidents";

export type Picked = { key: string; score: number } | null;

/* SRCH-4 / SRCH-5: earlier failures like this one, with their root cause and fix. */
export function SimilarPanel({
  pipelineId,
  error,
  title,
  picked,
  onPick,
}: {
  pipelineId: string;
  error: string;
  title: string;
  picked: Picked;
  onPick: (p: Picked) => void;
}) {
  const dError = useDebounced(error.trim(), 400);
  const dTitle = useDebounced(title.trim(), 400);
  const ready = !!pipelineId && dError.length >= 8;

  const q = useQuery({
    queryKey: ["similar", pipelineId, dError, dTitle],
    enabled: ready,
    staleTime: 60_000,
    placeholderData: (prev) => prev,
    queryFn: async () => {
      const r = await api.POST("/api/v1/incidents/similar", {
        body: { pipeline_id: pipelineId, error_message: dError, title: dTitle || null },
      });
      if (!r.data) throw new Error("similar failed");
      return r.data;
    },
  });

  return (
    <aside aria-label="Similar incidents" className="rounded-lg border border-line bg-surface p-5 lg:sticky lg:top-[calc(var(--nav)+24px)]">
      <h2 className="mb-1 text-xl">Similar incidents</h2>
      <p className="mb-4 text-sm text-muted">Earlier failures like this one, with what fixed them.</p>

      {!ready && <p className="text-base">Pick a pipeline and paste the error. Matches show up here.</p>}
      {ready && q.isError && <p className="text-sev1">Could not look for similar incidents.</p>}
      {ready && q.isPending && <p className="text-muted">Looking…</p>}
      {ready && q.data && q.data.length === 0 && <p>No earlier incident looks like this one.</p>}

      <ul className="space-y-4" aria-live="polite">
        {ready &&
          q.data?.map((m) => (
            <Match key={m.key} m={m} picked={picked?.key === m.key} onPick={() => onPick(picked?.key === m.key ? null : { key: m.key, score: m.score })} />
          ))}
      </ul>
    </aside>
  );
}

function Match({ m, picked, onPick }: { m: SimilarIncident; picked: boolean; onPick: () => void }) {
  return (
    <li className={`rounded-md border bg-bg p-4 ${picked ? "border-action" : "border-line"}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm">{m.key}</span>
        <StatusPill status={m.status} />
        {m.exact_match && <span className="inline-flex h-6 items-center rounded-sm bg-ok px-2 text-[13px] font-medium text-white">Exact match</span>}
        <span className="ml-auto text-sm font-medium">{Math.round(m.score * 100)}%</span>
      </div>
      <p className="font-medium">{m.title}</p>
      <p className="mb-3 text-sm text-muted">{m.pipeline_name}: {m.reason}</p>
      {(m.root_cause || m.resolution) && (
        <div className="mb-3 space-y-2 text-sm">
          {m.root_cause && (
            <div>
              <span className="text-muted">Root cause</span>
              <div className="line-clamp-2"><Markdown>{m.root_cause}</Markdown></div>
            </div>
          )}
          {m.resolution && (
            <div>
              <span className="text-muted">Fix{m.fix_type ? `, ${FIX_LABEL[m.fix_type as keyof typeof FIX_LABEL] ?? m.fix_type}` : ""}</span>
              <div className="line-clamp-3"><Markdown>{m.resolution}</Markdown></div>
            </div>
          )}
        </div>
      )}
      <div className="flex gap-3">
        <Button type="button" size="sm" variant={picked ? "secondary" : "primary"} aria-pressed={picked} onClick={onPick}>
          {picked ? "Linked as recurrence" : "Link as recurrence"}
        </Button>
        <Button size="sm" variant="secondary" asChild>
          <a href={`/incidents/${m.key}`} target="_blank" rel="noopener">Open {m.key}</a>
        </Button>
      </div>
    </li>
  );
}
