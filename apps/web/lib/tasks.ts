import type { Priority, TaskType } from "@/lib/api/types";

export const PRIORITIES: Priority[] = ["highest", "high", "medium", "low", "lowest"];
export const PRIORITY_LABEL: Record<Priority, string> = {
  highest: "Highest",
  high: "High",
  medium: "Medium",
  low: "Low",
  lowest: "Lowest",
};
/* Colour only where it means urgency; the rest stays neutral. */
export const PRIORITY_TONE: Record<Priority, string> = {
  highest: "text-sev1",
  high: "text-sev2",
  medium: "text-muted",
  low: "text-muted",
  lowest: "text-muted",
};

export const TYPES: TaskType[] = ["task", "bug", "investigation", "follow_up", "improvement"];
export const TYPE_LABEL: Record<TaskType, string> = {
  task: "Task",
  bug: "Bug",
  investigation: "Investigation",
  follow_up: "Follow-up",
  improvement: "Improvement",
};

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

export function formatDue(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short" }).format(new Date(iso + "T00:00:00"));
}
