"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { api } from "@/lib/api/client";
import { useChannel } from "@/lib/realtime";
import { cn } from "@/lib/utils";

import { useMe } from "./user-context";

export const timeAgo = (iso: string) => {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 90) return "just now";
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129_600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86_400)} d ago`;
};

/* NTF-1: unread count and the latest few. A pushed "notification" notice refetches; a minute poll covers a dropped socket. */
export function NotificationBell() {
  const me = useMe();
  const qc = useQueryClient();
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const box = React.useRef<HTMLDivElement>(null);
  const { data } = useQuery({
    queryKey: ["notifications", "recent"],
    queryFn: async () => (await api.GET("/api/v1/notifications", { params: { query: { limit: 8 } } })).data,
    refetchInterval: 60_000,
  });
  useChannel(`user:${me.id}`, () => void qc.invalidateQueries({ queryKey: ["notifications"] }));

  React.useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const unread = data?.unread_count ?? 0;
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  async function read(ids: string[], all = false) {
    await api.POST("/api/v1/notifications/read", { body: { ids, all } });
    await refresh();
  }

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        data-testid="bell"
        className="relative flex size-9 items-center justify-center rounded-sm border border-line hover:border-ink"
      >
        <Bell size={16} aria-hidden />
        {unread > 0 && (
          <span data-testid="unread" className="absolute -right-1.5 -top-1.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-sev1 px-1 text-[11px] font-medium text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 top-11 z-20 w-[min(380px,calc(100vw-24px))] rounded-lg border border-line bg-bg">
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <span className="font-medium">Notifications</span>
            <button type="button" disabled={!unread} onClick={() => read([], true)} className="link text-sm disabled:opacity-40">Mark all read</button>
          </div>
          <ul className="max-h-96 divide-y divide-line overflow-auto">
            {data?.items.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={async () => {
                    if (!n.read_at) await read([n.id]);
                    setOpen(false);
                    if (n.link) router.push(n.link);
                  }}
                  className={cn("block w-full px-4 py-3 text-left text-sm hover:bg-surface", !n.read_at && "border-l-2 border-action")}
                >
                  <span className={cn("block", !n.read_at && "font-medium")}>{n.title}</span>
                  {n.body && <span className="block truncate text-muted">{n.body}</span>}
                  <span className="block text-xs text-muted">{timeAgo(n.created_at)}</span>
                </button>
              </li>
            ))}
            {data?.items.length === 0 && <li className="px-4 py-6 text-sm text-muted">Nothing yet.</li>}
          </ul>
          <Link href="/notifications" onClick={() => setOpen(false)} className="link block border-t border-line px-4 py-2 text-sm">All notifications and settings</Link>
        </div>
      )}
    </div>
  );
}
