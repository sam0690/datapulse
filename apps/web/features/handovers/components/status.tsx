import type { HandoverCard } from "@/lib/api/types";
import { HANDOVER_STATUS, HANDOVER_TONE } from "@/lib/shifts";
import { cn } from "@/lib/utils";

export function HandoverStatus({ status }: { status: HandoverCard["status"] }) {
  return <span className={cn("inline-flex h-6 items-center rounded-sm border px-2 text-[13px] font-medium", HANDOVER_TONE[status])}>{HANDOVER_STATUS[status]}</span>;
}
