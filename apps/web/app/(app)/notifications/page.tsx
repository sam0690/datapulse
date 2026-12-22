"use client";

import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { timeAgo } from "@/components/shell/notification-bell";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/* NTF-1 and NTF-3: the full list, and which triggers reach you. Email and Slack channels come in v1.1. */
export default function Notifications() {
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ["notifications", "all"],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) =>
      (await api.GET("/api/v1/notifications", { params: { query: { limit: 30, before: pageParam } } })).data ?? { items: [], unread_count: 0 },
    getNextPageParam: (p) => (p.items.length === 30 ? p.items[p.items.length - 1].created_at : undefined),
  });
  const prefs = useQuery({
    queryKey: ["notification-prefs"],
    queryFn: async () => (await api.GET("/api/v1/notifications/preferences")).data ?? [],
  });
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const unread = list.data?.pages[0]?.unread_count ?? 0;

  async function toggle(type: string, enabled: boolean) {
    qc.setQueryData<NonNullable<typeof prefs.data>>(["notification-prefs"], (old) => old?.map((p) => (p.type === type ? { ...p, in_app: enabled } : p)));
    await api.PUT("/api/v1/notifications/preferences", { body: [{ type, channel: "in_app", enabled }] });
    await qc.invalidateQueries({ queryKey: ["notification-prefs"] });
  }
  async function readAll() {
    await api.POST("/api/v1/notifications/read", { body: { ids: [], all: true } });
    await qc.invalidateQueries({ queryKey: ["notifications"] });
  }

  return (
    <>
      <div className="mb-10 flex items-center gap-4">
        <h1 className="text-4xl">Notifications</h1>
        <Button variant="secondary" size="sm" disabled={!unread} onClick={readAll}>Mark all read</Button>
      </div>
      <div className="grid gap-16 lg:grid-cols-[1fr_380px]">
        <section aria-label="Notifications">
          <ul className="divide-y divide-line border-y border-line" data-testid="notification-list">
            {items.map((n) => (
              <li key={n.id} className={cn("py-3 text-sm", !n.read_at && "border-l-2 border-action pl-3")}>
                {n.link ? <Link href={n.link} className="link font-medium">{n.title}</Link> : <span className="font-medium">{n.title}</span>}
                {n.body && <span className="block text-muted">{n.body}</span>}
                <span className="block text-xs text-muted">{timeAgo(n.created_at)}</span>
              </li>
            ))}
            {items.length === 0 && <li className="py-4 text-muted">Nothing yet.</li>}
          </ul>
          {list.hasNextPage && <div className="mt-4"><Button variant="secondary" onClick={() => list.fetchNextPage()}>Show older</Button></div>}
        </section>
        <section aria-labelledby="prefs">
          <h2 id="prefs" className="mb-4 text-2xl">Tell me when</h2>
          <ul className="divide-y divide-line border-y border-line">
            {prefs.data?.map((p) => (
              <li key={p.type}>
                <label className="flex items-center gap-3 py-3 text-sm">
                  <input type="checkbox" className="size-4" checked={p.in_app} onChange={(e) => toggle(p.type, e.target.checked)} />
                  {p.label}
                </label>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-muted">In-app only for now. Email and Slack are planned.</p>
        </section>
      </div>
    </>
  );
}
