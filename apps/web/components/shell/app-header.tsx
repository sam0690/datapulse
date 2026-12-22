"use client";

import { Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";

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

  return (
    <>
      <header className="fixed inset-x-0 top-0 z-10 h-[var(--nav)] border-b border-line bg-bg">
        <div className="wrap flex h-full items-center gap-8">
          <a className="skip-link" href="#top">
            Skip to content
          </a>
          <Link href="/" className="flex items-center gap-2 text-xl font-medium tracking-tight">
            <Mark /> DataPulse
          </Link>
          <nav aria-label="Main" className="hidden items-center gap-6 md:flex">
            {nav.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                aria-current={link(n.href) ? "page" : undefined}
                className={cn(
                  "flex h-[var(--nav)] items-center border-b-2 border-transparent text-[15px] font-medium",
                  link(n.href) ? "border-ink" : "text-ink/80 hover:text-ink",
                )}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <OnShiftChip />
            <NotificationBell />
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="flex h-9 items-center gap-2 rounded-sm border border-line px-3 text-sm text-muted transition-colors hover:border-ink hover:text-ink"
            >
              <Search size={16} aria-hidden /> Search
              <kbd className="font-mono text-xs">Ctrl K</kbd>
            </button>
            <span className="hidden text-sm text-muted lg:inline" data-testid="whoami">
              {me.full_name}
            </span>
            <button
              type="button"
              className="hidden h-9 items-center rounded-sm px-3 text-sm font-medium hover:bg-surface md:flex"
              onClick={async () => {
                await fetch("/api/v1/auth/logout", { method: "POST", credentials: "include" });
                router.replace("/login");
                router.refresh();
              }}
            >
              Sign out
            </button>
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
      {open && (
        <div className="fixed inset-x-0 bottom-0 top-[var(--nav)] z-10 bg-bg md:hidden">
          <ul className="wrap">
            {nav.map((n) => (
              <li key={n.href} className="border-b border-line">
                <Link href={n.href} className="flex h-14 items-center text-lg font-medium">
                  {n.label}
                </Link>
              </li>
            ))}
            <li className="border-b border-line">
              <button
                type="button"
                className="flex h-14 w-full items-center text-lg font-medium"
                onClick={async () => {
                  await fetch("/api/v1/auth/logout", { method: "POST", credentials: "include" });
                  router.replace("/login");
                  router.refresh();
                }}
              >
                Sign out
              </button>
            </li>
          </ul>
        </div>
      )}
      <CommandPalette open={palette} onOpenChange={setPalette} />
    </>
  );
}
