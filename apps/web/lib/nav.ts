import { BookOpen, CalendarClock, CircleUser, LayoutDashboard, type LucideIcon, Settings, SquareKanban, TriangleAlert, Workflow } from "lucide-react";

import type { Role } from "@/lib/api/types";

/* One list drives the sidebar and the command palette. Modules join as phases land. */
export const NAV: { label: string; href: string; icon: LucideIcon; minRole?: Role }[] = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Incidents", href: "/incidents", icon: TriangleAlert },
  { label: "Board", href: "/boards/DM", icon: SquareKanban },
  { label: "My work", href: "/my-work", icon: CircleUser },
  { label: "Pipelines", href: "/pipelines", icon: Workflow },
  { label: "Shifts", href: "/shifts", icon: CalendarClock },
  { label: "Handovers", href: "/handovers", icon: BookOpen },
  { label: "Admin", href: "/admin/users", icon: Settings, minRole: "admin" },
];
