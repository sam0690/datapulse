"use client";

import { useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import { useRouter } from "next/navigation";
import * as React from "react";

import { api } from "@/lib/api/client";
import { useDebounced } from "@/lib/hooks";
import { NAV } from "@/lib/nav";
import { hasRole } from "@/lib/roles";

import { useMe } from "./user-context";

/* Ctrl+K: jump to a module, or search incidents, tasks and pipelines (SRCH-1). */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter();
  const me = useMe();
  const [text, setText] = React.useState("");
  const q = useDebounced(text.trim(), 200);
  const nav = NAV.filter((n) => !n.minRole || hasRole(me.roles, n.minRole));
  const results = useQuery({
    queryKey: ["search", q],
    enabled: open && q.length >= 2,
    staleTime: 30_000,
    queryFn: async () => (await api.GET("/api/v1/search", { params: { query: { q } } })).data,
  });
  const go = (href: string) => {
    onOpenChange(false);
    setText("");
    router.push(href);
  };
  const group = (heading: string, hits: { kind: string; ref: string; title: string; detail: string }[] | undefined, href: (r: string) => string) =>
    hits && hits.length > 0 ? (
      <Command.Group heading={heading} className="px-1 pb-2 text-sm text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
        {hits.map((h) => (
          <Command.Item key={`${h.kind}:${h.ref}`} value={`${h.kind} ${h.ref} ${h.title}`} onSelect={() => go(href(h.ref))}
            className="flex min-h-11 cursor-pointer items-center gap-3 rounded-sm px-2 text-base text-ink data-[selected=true]:bg-surface">
            <span className="w-20 shrink-0 font-mono text-sm">{h.kind === "pipeline" || h.kind === "pipeline_doc" ? "" : h.ref}</span>
            <span className="min-w-0 flex-1 truncate">{h.title}</span>
            <span className="shrink-0 text-sm text-muted">{h.detail}</span>
          </Command.Item>
        ))}
      </Command.Group>
    ) : null;

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Command palette"
      shouldFilter={false}
      overlayClassName="fixed inset-0 z-20 bg-ink/30"
      contentClassName="fixed left-1/2 top-24 z-20 w-[min(680px,calc(100vw-48px))] -translate-x-1/2 rounded-lg border border-line bg-bg"
    >
      <Command.Input value={text} onValueChange={setText} placeholder="Search incidents, tasks, pipelines, or go to…" className="h-12 w-full border-b border-line bg-transparent px-4 text-base outline-none" />
      <Command.List className="max-h-96 overflow-auto p-2">
        {q.length >= 2 && results.isPending && <p className="px-3 py-4 text-sm text-muted">Searching…</p>}
        {q.length >= 2 && results.data && !results.data.incidents.length && !results.data.tasks.length && !results.data.pipelines.length && !results.data.docs.length && (
          <p className="px-3 py-4 text-sm text-muted">Nothing matches &ldquo;{q}&rdquo;.</p>
        )}
        {group("Incidents", results.data?.incidents, (r) => `/incidents/${r}`)}
        {group("Tasks", results.data?.tasks, (r) => `/tasks/${r}`)}
        {group("Pipelines", results.data?.pipelines, (r) => `/pipelines/${r}`)}
        {group("Flow docs", results.data?.docs, (r) => `/pipelines/${r}/doc`)}
        <Command.Group heading="Go to" className="px-1 text-sm text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
          {nav
            .filter((n) => !text.trim() || n.label.toLowerCase().includes(text.trim().toLowerCase()))
            .map((n) => (
              <Command.Item key={n.href} value={`go ${n.label}`} onSelect={() => go(n.href)} className="flex h-11 cursor-pointer items-center rounded-sm px-2 text-base text-ink data-[selected=true]:bg-surface">
                {n.label}
              </Command.Item>
            ))}
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}
