"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useParams, useRouter } from "next/navigation";

import { TaskDetail } from "@/features/tasks/components/detail/task-detail";

/* Intercepting route: clicking a card opens the task over the board (URL changes, board stays). */
export default function TaskModal() {
  const { key } = useParams<{ key: string }>();
  const router = useRouter();
  return (
    <Dialog.Root open onOpenChange={(o) => !o && router.back()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-20 bg-ink/30" />
        <Dialog.Content aria-describedby={undefined} className="fixed inset-y-0 right-0 z-20 w-[min(1080px,100vw)] overflow-y-auto border-l border-line bg-bg p-8 focus:outline-none">
          <div className="mb-6 flex items-center justify-between">
            <Dialog.Title className="text-sm text-muted">Task {key}</Dialog.Title>
            <Dialog.Close className="h-9 rounded-sm border border-ink px-4 text-sm font-medium hover:bg-surface">Close</Dialog.Close>
          </div>
          <TaskDetail taskKey={key} modal />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
