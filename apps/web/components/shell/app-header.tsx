"use client";

import { KeyRound, LogOut, Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";

import { authService } from "@/features/auth/service";
import { hasRole } from "@/lib/roles";
import { NAV } from "@/lib/nav";
import { useRouter } from "next/navigation";

import { useMe } from "./user-context";
import { cn } from "@/lib/utils";

import { CommandPalette } from "./command-palette";
import { NotificationBell } from "./notification-bell";
import { OnShiftChip } from "./on-shift-chip";
import { Mark } from "./mark";

export function AppHeader() {
  const me = useMe();
  const router = useRouter();
  const nav = NAV.filter((n) => !n.minRole || hasRole(me.roles, n.minRole));
  const path = usePathname();
  const [open, setOpen] = React.useState(false);
  const [palette, setPalette] = React.useState(false);

  React.useEffect(() => setOpen(false), [path]);
  React.useEffect(() => {
    /* Keyboard-first for people on shift: c = log incident, / = search, g then i/p = go to. */
    let g = 0;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
        return;
      }
      const el = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || el.closest("input, textarea, select, [contenteditable], [role=dialog]")) return;
      if (Date.now() - g < 1000 && (e.key === "i" || e.key === "p")) {
        router.push(e.key === "i" ? "/incidents" : "/pipelines");
        g = 0;
      } else if (e.key === "g") g = Date.now();
      else if (e.key === "c" && hasRole(me.roles, "monitor")) router.push("/incidents/new");
      else if (e.key === "/") {
        const q = document.getElementById("q");
        if (q) {
          e.preventDefault();
          q.focus();
        } else setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [me.roles, router]);

  const link = (href: string) => path === href || path.startsWith(href + "/");

  const brand = (className: string) => (
    <Link href="/" className={cn("items-center gap-2 text-xl font-medium tracking-tight", className)}>
      <Mark /> DataPulse
    </Link>
  );

  /* Desktop: fixed sidebar holds navigation and "who" (shift, user). Top bar holds only actions. Mobile: same sidebar opens under the top bar. */
  return (
    <>
      <header className="fixed inset-x-0 top-0 z-10 h-[var(--nav)] border-b border-line bg-bg md:left-[var(--side)]">
        <div className="wrap flex h-full items-center gap-3">
          <a className="skip-link" href="#top">
            Skip to content
          </a>
          {brand("flex md:hidden")}
          <button
            type="button"
            aria-label="Search"
            onClick={() => setPalette(true)}
            className="ml-auto flex h-9 items-center gap-2 rounded-sm border border-line px-3 text-sm text-muted transition-colors hover:border-ink hover:text-ink md:ml-0 md:w-72"
          >
            <Search size={16} aria-hidden />
            <span className="hidden md:inline">Search or jump to…</span>
            <kbd className="ml-auto hidden font-mono text-xs md:inline">Ctrl K</kbd>
          </button>
          <div className="flex items-center gap-3 md:ml-auto">
            <NotificationBell />
            <button
              type="button"
              aria-label={open ? "Close menu" : "Open menu"}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className="flex size-11 items-center justify-center rounded-sm border border-ink md:hidden"
            >
              {open ? <X size={20} /> : <Menu size={20} />}
            </button>
          </div>
        </div>
      </header>
      <aside
        className={cn(
          "fixed bottom-0 left-0 top-[var(--nav)] z-10 w-full flex-col gap-4 overflow-y-auto border-r border-line bg-bg p-3 md:top-0 md:flex md:w-[var(--side)]",
          open ? "flex" : "hidden",
        )}
      >
        {brand("hidden h-9 shrink-0 px-3 md:flex")}
        <nav aria-label="Main" className="grid gap-1">
          {nav.map(({ href, label, icon: Icon, minRole }) => (
            <Link
              key={href}
              href={href}
              onClick={() => setOpen(false)}
              aria-current={link(href) ? "page" : undefined}
              className={cn(
                "flex h-11 items-center gap-3 rounded-sm px-3 text-[15px] font-medium md:h-10",
                link(href) ? "bg-surface text-ink" : "text-ink/70 hover:bg-surface hover:text-ink",
                minRole === "admin" && "mt-4",
              )}
            >
              <Icon size={18} aria-hidden /> {label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto grid grid-cols-1 gap-3">
          <OnShiftChip />
          <div className="flex items-center gap-2 border-t border-line pt-3">
            <span className="min-w-0 flex-1 truncate px-3 text-sm font-medium" data-testid="whoami">
              {me.full_name}
            </span>
            <Link
              href="/change-password"
              aria-label="Change password"
              title="Change password"
              className="flex size-11 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-surface hover:text-ink md:size-9"
            >
              <KeyRound size={18} aria-hidden />
            </Link>
            <button
              type="button"
              aria-label="Sign out"
              title="Sign out"
              className="flex size-11 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-surface hover:text-ink md:size-9"
              onClick={async () => {
                await authService.logout();
                router.replace("/login");
                router.refresh();
              }}
            >
              <LogOut size={18} aria-hidden />
            </button>
          </div>
        </div>
      </aside>
      <CommandPalette open={palette} onOpenChange={setPalette} />
    </>
  );
}
