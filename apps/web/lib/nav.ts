import type { Role } from "@/lib/api/types";

/* One list drives the header, the mobile sheet and the command palette. Modules join as phases land. */
export const NAV: { label: string; href: string; minRole?: Role }[] = [
  { label: "Dashboard", href: "/dashboard" },
  { label: "Incidents", href: "/incidents" },
  { label: "Board", href: "/boards/DM" },
  { label: "My work", href: "/my-work" },
  { label: "Pipelines", href: "/pipelines" },
  { label: "Shifts", href: "/shifts" },
  { label: "Handovers", href: "/handovers" },
  { label: "Admin", href: "/admin/users", minRole: "admin" },
];
