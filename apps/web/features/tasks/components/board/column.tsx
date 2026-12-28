import { useDroppable } from "@dnd-kit/core";
import { SortableContext, verticalListSortingStrategy } from "@dnd-kit/sortable";

import type { TaskCard } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { QuickAdd } from "./quick-add";
import { SortableCard } from "./sortable-card";

export function Column({ id, name, wip, cards, match, onAdded, canWrite }: {
  id: string; name: string; wip: number | null; cards: TaskCard[]; match: (t: TaskCard) => boolean; onAdded: () => void; canWrite: boolean;
}) {
  const { setNodeRef, isOver } = useDroppable({ id });
  const full = wip != null && cards.length >= wip;
  return (
    <section aria-label={name} className="flex w-72 shrink-0 flex-col rounded-lg bg-surface p-3">
      <h2 className="mb-3 flex items-baseline gap-2 text-base">
        {name}
        <span className={cn("font-mono text-sm", full ? "text-sev1" : "text-muted")}>{wip != null ? `${cards.length} / ${wip}` : cards.length}</span>
      </h2>
      <SortableContext items={cards.map((c) => c.key)} strategy={verticalListSortingStrategy}>
        <ul ref={setNodeRef} className={cn("mb-3 flex min-h-16 flex-1 flex-col gap-2 rounded-md", isOver && "bg-ink/5")}>
          {cards.map((t) => (
            <SortableCard key={t.key} t={t} dimmed={!match(t)} />
          ))}
        </ul>
      </SortableContext>
      {canWrite && <QuickAdd statusId={id} onAdded={onAdded} />}
    </section>
  );
}
