"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useBoardRealtime } from "@/lib/realtime";
import { hasRole } from "@/lib/roles";

import { NewTaskDialog } from "@/components/tasks/new-task-dialog";

import { BoardSwitcher } from "./board-switcher";
import { Kanban } from "./kanban";

export default function BoardPage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const [mine, setMine] = React.useState(false);
  const [q, setQ] = React.useState("");
  const view = useQuery({
    queryKey: ["board", id],
    queryFn: async () => {
      const r = await api.GET("/api/v1/boards/{ref}/view", { params: { path: { ref: id } } });
      if (r.response.status === 404) return null;
      if (!r.data) throw new Error("Could not load the board");
      return r.data;
    },
    refetchInterval: 60_000, // safety net if the socket is down
  });
  useBoardRealtime(view.data?.board.id);

  if (view.isPending) return <p className="text-muted">Loading…</p>;
  if (view.isError) return <p className="text-sev1">Could not load the board. Reload to try again.</p>;
  if (!view.data) return <p>Board {id} was not found.</p>;
  const b = view.data.board;
  const needle = q.trim().toLowerCase();
  const match = (t: { key: string; title: string; assignee: { id: string } | null }) =>
    (!mine || t.assignee?.id === me.id) && (!needle || t.title.toLowerCase().includes(needle) || t.key.toLowerCase().includes(needle));

  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="text-4xl">{b.name}</h1>
          <p className="mt-2 text-sm text-muted">Key prefix {b.key_prefix}{b.archived ? ", archived" : ""}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <BoardSwitcher current={b.key_prefix} />
          {hasRole(me.roles, "monitor") && !b.archived && <NewTaskDialog board={b.key_prefix} />}
          <Button variant="secondary" asChild>
            <Link href={`/boards/${b.key_prefix}/list`}>List view</Link>
          </Button>
        </div>
      </div>
      <div className="mb-4 flex flex-wrap items-center gap-4">
        <label className="sr-only" htmlFor="q">Filter cards</label>
        <input id="q" type="search" placeholder="Filter cards by title or key" value={q} onChange={(e) => setQ(e.target.value)} className="h-10 w-72 rounded-sm border border-ink/30 px-3 text-sm hover:border-ink" />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only my cards
        </label>
      </div>
      <Kanban view={view.data} canWrite={hasRole(me.roles, "monitor") && !b.archived} match={match} boardRef={id} />
    </>
  );
}
