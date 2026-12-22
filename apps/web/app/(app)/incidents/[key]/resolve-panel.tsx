"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { FileQueue, useFileQueue } from "@/components/incidents/file-queue";
import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { Incident } from "@/lib/api/types";
import { FIX_LABEL, FIX_TYPES } from "@/lib/incidents";

import type { Result } from "./use-incident";

/* INC-6: a resolve needs cause category, root cause, resolution steps and who resolved it. */
export function ResolvePanel({
  inc,
  onSubmit,
  onCancel,
}: {
  inc: Incident;
  onSubmit: (fields: Record<string, unknown>) => Promise<Result>;
  onCancel: () => void;
}) {
  const me = useMe();
  const causes = useQuery({
    queryKey: ["causes"],
    queryFn: async () => (await api.GET("/api/v1/cause-categories")).data ?? [],
    staleTime: Infinity,
  });
  const [v, setV] = React.useState({
    cause_category_id: inc.cause_category_id?.toString() ?? "",
    root_cause: inc.root_cause ?? "",
    resolution: inc.resolution ?? "",
    failure_reason: inc.failure_reason ?? "",
    fix_type: inc.fix_type ?? "",
    is_workaround: inc.is_workaround,
  });
  const files = useFileQueue(); // evidence for the fix: screenshots of the repaired run, a PDF report
  const [uploadError, setUploadError] = React.useState("");
  const [res, setRes] = React.useState<Result | null>(null);
  const [busy, setBusy] = React.useState(false);
  const err = (k: string) => (res && !res.ok ? res.fields[k] : undefined);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setUploadError("");
    // Files first: if one fails the incident stays open and nothing is half done. Files already sent are not sent twice.
    if (!(await files.send(inc.id))) {
      setBusy(false);
      setUploadError("A file did not upload. Remove it or try again; the incident is not resolved yet.");
      return;
    }
    const r = await onSubmit({
      cause_category_id: v.cause_category_id ? Number(v.cause_category_id) : undefined,
      root_cause: v.root_cause || undefined,
      resolution: v.resolution || undefined,
      failure_reason: v.failure_reason || undefined,
      fix_type: v.fix_type || undefined,
      is_workaround: v.is_workaround,
      resolved_by_id: me.id,
    });
    setBusy(false);
    setRes(r);
  }

  return (
    <form onSubmit={submit} className="mb-8 grid max-w-3xl gap-5 rounded-lg border border-line bg-surface p-6">
      <h2 className="text-xl">Resolve {inc.key}</h2>
      <p className="text-sm text-muted">The next person who sees this failure will read what you write here.</p>
      <Select
        label="Cause category"
        value={v.cause_category_id}
        onChange={(e) => setV({ ...v, cause_category_id: e.target.value })}
        error={err("cause_category_id")}
      >
        <option value="">Pick a cause</option>
        {causes.data?.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name.replaceAll("_", " ")}
          </option>
        ))}
      </Select>
      <Textarea label="Root cause" value={v.root_cause} onChange={(e) => setV({ ...v, root_cause: e.target.value })} error={err("root_cause")} hint="Markdown works." />
      <Textarea label="Resolution steps" rows={5} value={v.resolution} onChange={(e) => setV({ ...v, resolution: e.target.value })} error={err("resolution")} hint="Step by step, so someone else can repeat it." />
      <div className="grid gap-5 md:grid-cols-2">
        <Select label="Fix type" value={v.fix_type} onChange={(e) => setV({ ...v, fix_type: e.target.value })}>
          <option value="">Not set</option>
          {FIX_TYPES.map((f) => (
            <option key={f} value={f}>
              {FIX_LABEL[f]}
            </option>
          ))}
        </Select>
        <label className="flex items-center gap-2 self-end pb-3 text-sm">
          <input type="checkbox" checked={v.is_workaround} onChange={(e) => setV({ ...v, is_workaround: e.target.checked })} /> This is a workaround, not a fix
        </label>
      </div>
      <FileQueue q={files} locked={busy} legend="Attach evidence (optional)" />
      <div className="flex items-center gap-4">
        <Button type="submit" disabled={busy}>
          Resolve incident
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <p role="status" className="text-sm text-sev1">
          {busy ? "Saving…" : uploadError || (res && !res.ok ? res.message : "")}
        </p>
      </div>
    </form>
  );
}
