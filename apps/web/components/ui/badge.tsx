import { cn } from "@/lib/utils";

const tone: Record<string, string> = {
  P0: "border-sev1 bg-sev1 text-white",
  P1: "border-sev1 text-sev1",
  P2: "border-sev2 text-sev2",
  P3: "border-line text-muted",
  P4: "border-line text-muted",
  muted: "border-line text-muted",
  ok: "border-ok text-ok",
};

/* State only: criticality and archive status. Never decoration. */
export function Badge({ tone: t, children }: { tone: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex h-6 items-center rounded-sm border px-2 text-[13px] font-medium", tone[t] ?? tone.muted)}>
      {children}
    </span>
  );
}
