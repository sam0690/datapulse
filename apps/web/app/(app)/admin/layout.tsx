"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const TABS = [
  { href: "/admin/users", label: "Users" },
  { href: "/admin/causes", label: "Cause categories" },
  { href: "/admin/audit", label: "Audit log" },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <>
      <nav aria-label="Admin" className="mb-10 flex gap-6 border-b border-line">
        {TABS.map((t) => (
          <Link key={t.href} href={t.href} aria-current={path.startsWith(t.href) ? "page" : undefined} className={cn("-mb-px border-b-2 border-transparent pb-3 text-[15px] font-medium", path.startsWith(t.href) ? "border-ink" : "text-ink/70 hover:text-ink")}>
            {t.label}
          </Link>
        ))}
      </nav>
      {children}
    </>
  );
}
