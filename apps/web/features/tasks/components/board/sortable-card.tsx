import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

import type { TaskCard } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { CardBody, GripIcon } from "../card";

export function SortableCard({ t, dimmed }: { t: TaskCard; dimmed: boolean }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: t.key });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("list-none touch-manipulation", isDragging && "opacity-30")}
      {...listeners}
    >
      <CardBody
        t={t}
        dimmed={dimmed}
        handle={
          <button type="button" aria-label={`Move ${t.key}. Press space, then arrow keys.`} className="rounded-sm p-0.5 hover:bg-surface" {...attributes}>
            <GripIcon />
          </button>
        }
      />
    </li>
  );
}
