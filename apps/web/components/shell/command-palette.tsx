"use client";

import { Command } from "cmdk";
import { useRouter } from "next/navigation";

import { NAV } from "@/lib/nav";
import { hasRole } from "@/lib/roles";

import { useMe } from "./user-context";

/* Stub: jumps between modules. Global incident/task/doc search plugs in with Phase 1 (SRCH-1). */
export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const router = useRouter();
  const me = useMe();
  const nav = NAV.filter((n) => !n.minRole || hasRole(me.roles, n.minRole));
  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Command palette"
      overlayClassName="fixed inset-0 z-20 bg-ink/30"
      contentClassName="fixed left-1/2 top-24 z-20 w-[min(560px,calc(100vw-48px))] -translate-x-1/2 rounded-lg border border-line bg-bg"
    >
      <Command.Input
        placeholder="Go to…"
        className="h-12 w-full border-b border-line bg-transparent px-4 text-base outline-none"
      />
      <Command.List className="max-h-80 overflow-auto p-2">
        <Command.Empty className="px-3 py-6 text-sm text-muted">Nothing matches.</Command.Empty>
        {nav.map((n) => (
          <Command.Item
            key={n.href}
            value={n.label}
            onSelect={() => {
              onOpenChange(false);
              router.push(n.href);
            }}
            className="flex h-11 cursor-pointer items-center rounded-sm px-3 data-[selected=true]:bg-surface"
          >
            {n.label}
          </Command.Item>
        ))}
      </Command.List>
    </Command.Dialog>
  );
}
