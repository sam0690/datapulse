"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { dayLabel } from "@/lib/shifts";
import { cn } from "@/lib/utils";

/* A failed request must never read as "all clear": say so, and offer a retry. */
export function LoadError({ retry }: { retry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-sev1">
      Could not load. Figures may be missing or out of date.
      <Button type="button" size="sm" variant="secondary" onClick={retry}>Retry</Button>
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-sm bg-surface", className)} />;
}

export function Card<T>({
  title, aside, query, empty, emptyText = "No data for these filters.", className, children, testId,
}: {
  title: string;
  aside?: React.ReactNode;
  query: UseQueryResult<T>;
  empty: (data: T) => boolean;
  emptyText?: string;
  className?: string;
  children: (data: T) => React.ReactNode;
  testId?: string;
}) {
  const { data, isError, isPlaceholderData, refetch } = query;
  return (
    <section aria-label={title} data-testid={testId} className={cn("dash-card min-w-0 p-5", className)}>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg">{title}</h2>
        {aside}
      </div>
      {isError && <div className="mb-3"><LoadError retry={() => void refetch()} /></div>}
      {data === undefined ? (
        !isError && <div className="grid gap-2"><Skeleton className="h-6" /><Skeleton className="h-6" /><Skeleton className="h-6" /></div>
      ) : (
        <div className={cn(isPlaceholderData && "opacity-60")}>
          {empty(data) ? <p className="text-sm text-muted">{emptyText}</p> : children(data)}
        </div>
      )}
    </section>
  );
}

/* Incidents and resolved over time: plain elements, one tab stop, arrow keys or pointer to read a bar. */
export function Trend({ points: days }: { points: { day: string; incidents: number; resolved: number }[] }) {
  // Past a month, daily bars are thinner than a pixel on a phone: sum them by week.
  const unit = days.length > 31 ? "week" : "day";
  const size = unit === "week" ? 7 : 1;
  const points = Array.from({ length: Math.ceil(days.length / size) }, (_, k) => {
    const part = days.slice(k * size, (k + 1) * size);
    return { day: part[0].day, incidents: part.reduce((a, p) => a + p.incidents, 0), resolved: part.reduce((a, p) => a + p.resolved, 0) };
  });
  const label = (day: string) => dayLabel(day) + (days.length > 180 ? ` ${day.slice(0, 4)}` : "");
  const [at, setAt] = React.useState<number | null>(null);
  const max = Math.max(1, ...points.flatMap((p) => [p.incidents, p.resolved]));
  const total = points.reduce((a, p) => a + p.incidents, 0);
  const sel = at === null ? undefined : points[at];
  const bar = (v: number, color: string) => (
    <span className={cn("block min-w-0 max-w-3 flex-1 rounded-t-[4px]", color)} style={{ height: `${(v / max) * 100}%`, minHeight: v ? 2 : 0 }} />
  );
  const onKey = (e: React.KeyboardEvent) => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    setAt(Math.min(points.length - 1, Math.max(0, (at ?? points.length) + step)));
  };
  const key = (color: string, label: string) => (
    <span className="flex items-center gap-1.5"><span aria-hidden className={cn("size-2.5 rounded-[2px]", color)} />{label}</span>
  );
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
        <div className="flex gap-4">{key("bg-action", "Incidents")}{key("bg-[var(--resolved)]", "Resolved")}</div>
        <span aria-live="polite" className="font-mono text-ink">
          {sel ? `${unit === "week" ? "Week of " : ""}${label(sel.day)}: ${sel.incidents} incidents, ${sel.resolved} resolved` : `Peak ${max} per ${unit}`}
        </span>
      </div>
      <div
        className={cn("flex h-44 items-end border-b border-line", points.length > 26 ? "gap-0" : "gap-0.5")}
        role="img"
        aria-label={`Incidents per ${unit}, ${total} in total. Use arrow keys to read each ${unit}.`}
        data-testid="trend"
        tabIndex={0}
        onKeyDown={onKey}
        onPointerLeave={() => setAt(null)}
      >
        {points.map((p, i) => (
          <div key={p.day} onPointerEnter={() => setAt(i)} className={cn("flex h-full min-w-0 flex-1 items-end justify-center gap-px", at === i && "bg-surface")}>
            {bar(p.incidents, "bg-action")}
            {bar(p.resolved, "bg-[var(--resolved)]")}
          </div>
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted">
        <span>{days[0] && label(days[0].day)}</span>
        <span>{days.length > 0 && label(days[days.length - 1].day)}</span>
      </div>
    </div>
  );
}

export function Bars({ rows }: { rows: { label: string; value: number; href?: string; note?: string }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="grid grid-cols-1 gap-3 text-sm">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="mb-1 flex items-baseline gap-2">
            {r.href ? <Link href={r.href} className="link truncate">{r.label}</Link> : <span className="truncate">{r.label}</span>}
            {r.note && <span className="ml-auto whitespace-nowrap text-xs text-muted">{r.note}</span>}
            <span className={cn("font-mono font-medium", !r.note && "ml-auto")}>{r.value}</span>
          </div>
          <span aria-hidden className="block h-1.5 rounded-full bg-surface">
            <span className="block h-full rounded-full bg-action" style={{ width: `${(r.value / max) * 100}%` }} />
          </span>
        </li>
      ))}
    </ul>
  );
}
