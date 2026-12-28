"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import type { Task } from "@/lib/api/types";

export function EditText({ t, patch, onDone }: { t: Task; patch: (b: Record<string, unknown>) => Promise<boolean>; onDone: () => void }) {
  const [title, setTitle] = React.useState(t.title);
  const [desc, setDesc] = React.useState(t.description ?? "");
  const [busy, setBusy] = React.useState(false);
  return (
    <form
      className="grid gap-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        if (await patch({ title, description: desc || null })) onDone();
        setBusy(false);
      }}
    >
      <Field label="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
      <Textarea label="Description" rows={6} value={desc} onChange={(e) => setDesc(e.target.value)} hint="Markdown works." />
      <div className="flex gap-3">
        <Button type="submit" disabled={busy || !title.trim()}>Save changes</Button>
        <Button type="button" variant="secondary" onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}
