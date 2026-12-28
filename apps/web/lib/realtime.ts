"use client";

import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { queryKeys } from "@/lib/api/query-keys";

/*
 * One WebSocket per tab (TSK-7). The server only says "something changed on board X", so we
 * invalidate the board's queries and let TanStack refetch through the normal REST endpoints.
 * Dev: set NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws (Next's dev proxy does not carry sockets).
 * Prod: same origin, wss://host/ws through the reverse proxy.
 */
type Listener = (msg: { channel: string; type?: string; key?: string }) => void;

const listeners = new Set<Listener>();
const wanted = new Map<string, number>(); // channel -> subscriber count
let ws: WebSocket | null = null;
let retry = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
let opened = 0;

const url = () =>
  process.env.NEXT_PUBLIC_WS_URL ?? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

function send(obj: unknown) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function connect() {
  if (ws || typeof window === "undefined" || wanted.size === 0) return;
  ws = new WebSocket(url());
  ws.onopen = () => {
    retry = 0;
    opened += 1;
    send({ subscribe: [...wanted.keys()] });
    // After a reconnect we may have missed notices: tell listeners to refetch everything.
    if (opened > 1) listeners.forEach((l) => l({ channel: "*", type: "reconnected" }));
  };
  ws.onmessage = (e) => {
    try {
      const m = JSON.parse(e.data);
      if (m.channel) listeners.forEach((l) => l(m));
    } catch {
      /* ignore malformed frames */
    }
  };
  ws.onclose = () => {
    ws = null;
    if (wanted.size === 0) return;
    timer = setTimeout(connect, Math.min(15_000, 1000 * 2 ** retry++));
  };
}

export function useChannel(channel: string | null, onMessage: Listener) {
  const cb = React.useRef(onMessage);
  cb.current = onMessage;
  React.useEffect(() => {
    if (!channel) return;
    const l: Listener = (m) => (m.channel === channel || m.channel === "*") && cb.current(m);
    listeners.add(l);
    wanted.set(channel, (wanted.get(channel) ?? 0) + 1);
    if (!ws) connect();
    else send({ subscribe: [channel] });
    return () => {
      listeners.delete(l);
      const n = (wanted.get(channel) ?? 1) - 1;
      if (n <= 0) {
        wanted.delete(channel);
        send({ unsubscribe: [channel] });
        if (wanted.size === 0) {
          if (timer) clearTimeout(timer);
          ws?.close();
          ws = null;
        }
      } else wanted.set(channel, n);
    };
  }, [channel]);
}

/* Refetch the board and any open task when a notice for this board arrives. */
export function useBoardRealtime(boardId: string | undefined) {
  const qc = useQueryClient();
  useChannel(boardId ? `board:${boardId}` : null, (m) => {
    void qc.invalidateQueries({ queryKey: queryKeys.board.all });
    void qc.invalidateQueries({ queryKey: queryKeys.tasks.all });
    if (m.key) {
      void qc.invalidateQueries({ queryKey: queryKeys.tasks.detail(m.key) });
      void qc.invalidateQueries({ queryKey: queryKeys.tasks.timeline(m.key) });
    } else void qc.invalidateQueries({ queryKey: queryKeys.tasks.details });
  });
}
