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
      className="hidden h-9 items-center gap-2 rounded-sm border border-line px-3 text-sm hover:border-ink xl:flex"
      title={`${s.name} shift, ${hm(s.starts_at, s.timezone)}–${hm(s.ends_at, s.timezone)}`}
    >
      <span className="size-2 rounded-full bg-ok" aria-hidden />
      <span className="font-medium">{s.name}</span>
      <span className="text-muted">{s.primary ? s.primary.full_name : "no primary"}</span>
    </Link>
  );
}
