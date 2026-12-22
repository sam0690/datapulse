"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { api } from "@/lib/api/client";
import { useDebounced } from "@/lib/hooks";

/* ADM-4: who did what, when, with before and after values. Newest first, paged by id. */
export default function Audit() {
  const [f, setF] = React.useState({ action: "", entity: "" });
  const action = useDebounced(f.action, 250);
  const entity = useDebounced(f.entity, 250);
  const list = useInfiniteQuery({
    queryKey: ["audit", action, entity],
    initialPageParam: undefined as number | undefined,
    queryFn: async ({ pageParam }) =>
      (await api.GET("/api/v1/admin/audit-log", { params: { query: { action: action || undefined, entity_type: entity || undefined, before: pageParam, limit: 50 } } })).data ?? { items: [], next_before: null },
    getNextPageParam: (p) => p.next_before ?? undefined,
  });
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <>
      <h1 className="mb-8 text-4xl">Audit log</h1>
      <div className="mb-6 grid max-w-2xl gap-4 sm:grid-cols-2">
        <Field label="Action starts with" placeholder="pipeline_doc." value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })} />
        <Field label="Entity type" placeholder="handover" value={f.entity} onChange={(e) => setF({ ...f, entity: e.target.value })} />
      </div>
      <div className="overflow-x-auto border-y border-line">
        <table className="w-full min-w-[800px] text-sm" data-testid="audit">
          <thead><tr className="border-b border-line text-left text-muted"><th className="py-2 pr-3 font-medium">When</th><th className="pr-3 font-medium">Who</th><th className="pr-3 font-medium">Action</th><th className="font-medium">Details</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-line align-top last:border-0">
                <td className="whitespace-nowrap py-2 pr-3 text-muted">{new Date(r.occurred_at).toLocaleString()}</td>
                <td className="pr-3">{r.actor_name ?? "System"}</td>
                <td className="pr-3 font-mono">{r.action}</td>
                <td>
                  {(r.before || r.after) && (
                    <details>
                      <summary className="cursor-pointer text-muted">{r.entity_type}</summary>
                      <pre className="mt-1 max-w-xl overflow-x-auto rounded-sm bg-surface p-2 text-xs">{JSON.stringify({ before: r.before, after: r.after }, null, 2)}</pre>
                    </details>
                  )}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={4} className="py-4 text-muted">Nothing matches.</td></tr>}
          </tbody>
        </table>
      </div>
      {list.hasNextPage && <div className="mt-4"><Button variant="secondary" onClick={() => list.fetchNextPage()}>Show older</Button></div>}
    </>
  );
}
