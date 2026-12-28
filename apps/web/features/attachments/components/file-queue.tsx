"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";

import { ACCEPT, checkFile, mb } from "../files";
import { uploadFile } from "../service";

export type QueuedFile = { file: File; state: "waiting" | "done" | "error"; error?: string };
const MAX_FILES = 10;

/* Files picked now, sent to storage when the incident id is known (log form) or just before saving (resolve). */
export function useFileQueue() {
  const [items, setItems] = React.useState<QueuedFile[]>([]);
  const ref = React.useRef(items);
  ref.current = items;

  const add = (list: FileList | null) => {
    const next = Array.from(list ?? []).map((file): QueuedFile => {
      const error = checkFile(file);
      return error ? { file, state: "error", error } : { file, state: "waiting" };
    });
    setItems((all) => [...all, ...next].slice(0, MAX_FILES));
  };
  const remove = (i: number) => setItems((all) => all.filter((_, j) => j !== i));

  /* Upload whatever is waiting or failed for a server reason. True when nothing is left to send. */
  async function send(entityId: string): Promise<boolean> {
    let ok = true;
    for (const item of ref.current) {
      if (item.state === "done" || checkFile(item.file)) continue;
      const error = await uploadFile(entityId, item.file);
      setItems((all) => all.map((x) => (x.file === item.file ? { ...x, state: error ? "error" : "done", error: error ?? undefined } : x)));
      if (error) ok = false;
    }
    return ok;
  }
  return { items, add, remove, send };
}

export function FileQueue({ q, locked = false, legend = "Attachments (optional)" }: { q: ReturnType<typeof useFileQueue>; locked?: boolean; legend?: string }) {
  const input = React.useRef<HTMLInputElement>(null);
  return (
    <fieldset className="grid gap-2">
      <legend className="text-sm font-medium">{legend}</legend>
      <div className="flex items-center gap-4">
        <input
          ref={input}
          type="file"
          multiple
          accept={ACCEPT}
          className="sr-only"
          data-testid="file-queue-input"
          disabled={locked}
          onChange={(e) => {
            q.add(e.target.files);
            e.target.value = "";
          }}
        />
        <Button type="button" variant="secondary" size="sm" disabled={locked || q.items.length >= MAX_FILES} onClick={() => input.current?.click()}>
          Add files
        </Button>
        <span className="text-sm text-muted">Screenshots and PDFs, up to 25 MB each, {MAX_FILES} files.</span>
      </div>
      {q.items.length > 0 && (
        <ul className="divide-y divide-line border-y border-line text-sm" data-testid="file-queue">
          {q.items.map((f, i) => (
            <li key={`${f.file.name}-${i}`} className="flex items-center gap-3 py-2">
              <span className="min-w-0 flex-1 truncate">{f.file.name}</span>
              <span className="text-muted">{mb(f.file.size)}</span>
              {f.state === "done" && <span className="text-ok">Uploaded</span>}
              {f.state === "waiting" && <span className="text-muted">{locked ? "Uploading…" : "Ready"}</span>}
              {f.state === "error" && <span className="text-sev1">{f.error}</span>}
              {!locked && f.state !== "done" && (
                <button type="button" className="text-muted underline hover:text-ink" onClick={() => q.remove(i)}>
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}
