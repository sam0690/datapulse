"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { api } from "@/lib/api/client";
import { hm } from "@/lib/shifts";

/* SHF-3: who is on shift right now. Refreshes each minute so a shift change shows without a reload. */
export function OnShiftChip() {
  const { data } = useQuery({
    queryKey: ["shifts", "current"],
    queryFn: async () => (await api.GET("/api/v1/shifts/current")).data ?? [],
    refetchInterval: 60_000,
  });
  const s = data?.[0];
  if (!s) return null;
  return (
    <Link
      href="/shifts"
      data-testid="on-shift"
      className="block rounded-sm border border-line px-3 py-2 text-sm hover:border-ink"
      title={`${s.name} shift, ${hm(s.starts_at, s.timezone)}–${hm(s.ends_at, s.timezone)}`}
    >
      <span className="flex items-center gap-2 text-muted">
        <span className="size-2 rounded-full bg-ok" aria-hidden />
        {s.name} shift
      </span>
      <span className="block truncate font-medium">{s.primary ? s.primary.full_name : "no primary"}</span>
    </Link>
  );
}
