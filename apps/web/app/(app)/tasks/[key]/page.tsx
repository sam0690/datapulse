"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { TaskDetail } from "@/features/tasks/components/detail/task-detail";

export default function TaskPage() {
  const { key } = useParams<{ key: string }>();
  return (
    <>
      <p className="mb-6 text-sm">
        <Link href="/boards/DM" className="link">Board</Link>
      </p>
      <TaskDetail taskKey={key} />
    </>
  );
}
