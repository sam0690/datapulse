"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { api } from "@/lib/api/client";
import { hasRole } from "@/lib/roles";

/* Pick another board; leads can add one (TSK-3). Every board gets the default workflow. */
export function BoardSwitcher({ current }: { current: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();
  const boards = useQuery({ queryKey: ["boards"], queryFn: async () => (await api.GET("/api/v1/boards")).data ?? [] });
  const [adding, setAdding] = React.useState(false);
  const [v, setV] = React.useState({ key_prefix: "", name: "" });
  const [msg, setMsg] = React.useState("");

  async function create(e: React.FormEvent) {
    e.preventDefault();
    const r = await api.POST("/api/v1/boards", { body: { key_prefix: v.key_prefix.toUpperCase(), name: v.name } });
    if (r.data) {
      await qc.invalidateQueries({ queryKey: ["boards"] });
      router.push(`/boards/${r.data.key_prefix}`);
    } else setMsg(r.response.status === 409 ? "That key prefix is taken." : "Use 2 to 6 capital letters or digits for the prefix, and a name.");
  }

  return (
    <>
      <label className="sr-only" htmlFor="board-switch">Board</label>
      <select id="board-switch" value={current} onChange={(e) => router.push(`/boards/${e.target.value}`)} className="h-11 rounded-sm border border-ink/30 bg-bg px-3">
        {boards.data?.map((b) => (
          <option key={b.id} value={b.key_prefix}>{b.name} ({b.key_prefix})</option>
        ))}
      </select>
      {hasRole(me.roles, "lead") && (
        <>
          <Button variant="secondary" onClick={() => setAdding(!adding)} aria-expanded={adding}>New board</Button>
          {adding && (
            <form onSubmit={create} className="flex basis-full flex-wrap items-end gap-3">
              <Field label="Key prefix (e.g. OPS)" value={v.key_prefix} onChange={(e) => setV({ ...v, key_prefix: e.target.value })} className="w-40 uppercase" />
              <Field label="Name" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} className="w-64" />
              <Button type="submit">Create board</Button>
              <p role="status" className="pb-3 text-sm text-sev1">{msg}</p>
            </form>
          )}
        </>
      )}
    </>
  );
}
