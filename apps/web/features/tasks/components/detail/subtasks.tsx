"use client";

import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import type { Task } from "@/lib/api/types";

import { useTaskWriters } from "../../hooks";
import { Section } from "./section";

export function Subtasks({ t, canWrite, refresh }: { t: Task; canWrite: boolean; refresh: () => void }) {
  const { create } = useTaskWriters();
  const [title, setTitle] = React.useState("");
  const [msg, setMsg] = React.useState("");
  if (t.parent) return null; // subtasks cannot have subtasks
  async function add(e: React.FormEvent) {
    e.preventDefault();
    const r = await create({ title: title.trim(), parent_key: t.key, board: t.board_key });
    if (r.data) {
      setTitle("");
      setMsg("");
      refresh();
    } else setMsg("Could not add the subtask.");
  }
  return (
    <Section title="Subtasks">
      <ul className="mb-4 divide-y divide-line border-y border-line">
        {t.subtasks.map((s) => (
          <li key={s.key} className="flex flex-wrap items-center gap-3 py-3 text-sm">
            <Link href={`/tasks/${s.key}`} className="link font-mono">{s.key}</Link>
            <span className="min-w-0 flex-1 truncate">{s.title}</span>
            <span className="text-muted">{s.status.name}</span>
          </li>
        ))}
        {t.subtasks.length === 0 && <li className="py-3 text-muted">No subtasks.</li>}
      </ul>
      {canWrite && (
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Field label="New subtask" value={title} onChange={(e) => setTitle(e.target.value)} className="w-72" />
          <Button type="submit" size="sm" disabled={!title.trim()}>Add subtask</Button>
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </form>
      )}
    </Section>
  );
}
