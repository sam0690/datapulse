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
  // shifts may overlap: stay two lines high, name everyone who is primary
  const names = data.flatMap((x) => (x.primary ? [x.primary.full_name] : [])).join(", ");
  return (
    <Link
      href="/shifts"
      data-testid="on-shift"
      className="block rounded-sm border border-line px-3 py-2 text-sm hover:border-ink"
      title={data.map((x) => `${x.name} shift, ${hm(x.starts_at, x.timezone)}–${hm(x.ends_at, x.timezone)}: ${x.primary?.full_name ?? "no primary"}`).join("\n")}
    >
      <span className="flex items-center gap-2 text-muted">
        <span className="size-2 rounded-full bg-ok" aria-hidden />
        {data.length > 1 ? `${data.length} shifts on` : `${s.name} shift`}
      </span>
      <span className="block truncate font-medium">{names || "no primary"}</span>
    </Link>
  );
}
