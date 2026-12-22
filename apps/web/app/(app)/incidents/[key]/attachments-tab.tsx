"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { Attachment, Incident } from "@/lib/api/types";
import { formatTime } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

const ACCEPT = "image/png,image/jpeg,image/webp,image/heic,application/pdf";
const mb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

/* presign -> PUT straight to storage -> complete (INC-8, §13.9). */
async function uploadFile(inc: Incident, file: File): Promise<string | null> {
  const p = await api.POST("/api/v1/attachments/presign", {
    body: { entity_type: "incident", entity_id: inc.id, filename: file.name, content_type: file.type, size_bytes: file.size },
  });
  if (!p.data) return ((p.error as { detail?: string })?.detail) ?? "Could not start the upload.";
  const put = await fetch(p.data.upload_url, { method: "PUT", headers: p.data.headers, body: file }).catch(() => null);
  if (!put?.ok) return "The upload to storage failed.";
  const c = await api.POST("/api/v1/attachments/complete", { body: { attachment_id: p.data.attachment_id } });
  return c.data ? null : ((c.error as { detail?: string })?.detail ?? "Could not finish the upload.");
}

function Thumb({ a }: { a: Attachment }) {
  const url = useQuery({
    queryKey: ["att-thumb", a.id],
    enabled: a.has_thumbnail && a.scan_status === "clean",
    staleTime: 4 * 60_000,
    queryFn: async () => (await api.GET("/api/v1/attachments/{attachment_id}/download", { params: { path: { attachment_id: a.id }, query: { thumb: "1" } } })).data?.url,
  });
  return url.data ? (
    // eslint-disable-next-line @next/next/no-img-element -- presigned storage URL, not optimisable
    <img src={url.data} alt={`Preview of ${a.filename}`} className="size-16 rounded-sm border border-line object-cover" />
  ) : (
    <div className="flex size-16 items-center justify-center rounded-sm border border-line bg-surface text-xs text-muted">
      {a.content_type === "application/pdf" ? "PDF" : "File"}
    </div>
  );
}

export function AttachmentsTab({ inc }: { inc: Incident }) {
  const me = useMe();
  const qc = useQueryClient();
  const canWrite = hasRole(me.roles, "monitor");
  const [msg, setMsg] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const input = React.useRef<HTMLInputElement>(null);

  const list = useQuery({
    queryKey: ["incident-attachments", inc.id],
    queryFn: async () => (await api.GET("/api/v1/attachments", { params: { query: { entity_type: "incident", entity_id: inc.id } } })).data ?? [],
    refetchInterval: (q) => (q.state.data?.some((a) => a.scan_status === "pending") ? 3000 : false), // wait for the worker's check
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["incident-attachments", inc.id] });
    void qc.invalidateQueries({ queryKey: ["incident-timeline", inc.key] });
  };

  async function onPick(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    setBusy(true);
    setMsg("");
    for (const f of files) {
      const err = await uploadFile(inc, f);
      if (err) setMsg(`${f.name}: ${err}`);
    }
    setBusy(false);
    refresh();
  }
  const del = useMutation({
    mutationFn: async (id: string) => api.DELETE("/api/v1/attachments/{attachment_id}", { params: { path: { attachment_id: id } } }),
    onSuccess: refresh,
  });
  async function open(a: Attachment) {
    const r = await api.GET("/api/v1/attachments/{attachment_id}/download", { params: { path: { attachment_id: a.id } } });
    if (r.data) window.open(r.data.url, "_blank", "noopener");
  }

  return (
    <div className="max-w-3xl">
      {canWrite && (
        <div className="mb-8 flex items-center gap-4">
          <input ref={input} type="file" multiple accept={ACCEPT} className="sr-only" id="att-file" onChange={onPick} />
          <Button type="button" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? "Uploading…" : "Attach files"}
          </Button>
          <p className="text-sm text-muted">Screenshots (PNG, JPEG, WebP, HEIC) and PDFs, up to 25 MB each. Paste long logs into the log field instead.</p>
        </div>
      )}
      <p role="status" className="mb-4 text-sm text-sev1">{msg}</p>
      <ul className="divide-y divide-line border-y border-line">
        {list.data?.map((a) => (
          <li key={a.id} className="flex items-center gap-4 py-3">
            <Thumb a={a} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{a.filename}</p>
              <p className="text-sm text-muted">
                {mb(a.size_bytes)}, {a.uploaded_by.full_name}, {formatTime(a.created_at, me.timezone)}
                {a.scan_status === "pending" && " · Checking the file…"}
              </p>
            </div>
            <Button size="sm" variant="secondary" disabled={a.scan_status !== "clean"} onClick={() => open(a)}>
              Open file
            </Button>
            {canWrite && (
              <button type="button" className="text-sm text-muted underline hover:text-ink" onClick={() => confirm(`Remove ${a.filename}?`) && del.mutate(a.id)}>
                Remove
              </button>
            )}
          </li>
        ))}
        {list.data?.length === 0 && <li className="py-4 text-muted">No attachments yet.</li>}
      </ul>
    </div>
  );
}
