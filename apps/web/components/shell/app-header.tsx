"use client";

import { Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";

import { NAV } from "@/lib/nav";
import { cn } from "@/lib/utils";

import { CommandPalette } from "./command-palette";
import { Mark } from "./mark";

export function AppHeader({ user }: { user?: { name: string } }) {
  const path = usePathname();
  const [open, setOpen] = React.useState(false);
  const [palette, setPalette] = React.useState(false);

  React.useEffect(() => setOpen(false), [path]);
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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
            {NAV.map((n) => (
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
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="flex h-9 items-center gap-2 rounded-sm border border-line px-3 text-sm text-muted transition-colors hover:border-ink hover:text-ink"
            >
              <Search size={16} aria-hidden /> Search
              <kbd className="font-mono text-xs">Ctrl K</kbd>
            </button>
            {user && (
              <span className="hidden text-sm text-muted lg:inline" data-testid="whoami">
                {user.name}
              </span>
            )}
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
            {NAV.map((n) => (
              <li key={n.href} className="border-b border-line">
                <Link href={n.href} className="flex h-14 items-center text-lg font-medium">
                  {n.label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <CommandPalette open={palette} onOpenChange={setPalette} />
    </>
  );
}
