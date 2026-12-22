import type { Role } from "@/lib/api/types";

/* One list drives the header, the mobile sheet and the command palette. Modules join as phases land. */
export const NAV: { label: string; href: string; minRole?: Role }[] = [
  { label: "Incidents", href: "/incidents" },
  { label: "Pipelines", href: "/pipelines" },
  { label: "Admin", href: "/admin/users", minRole: "admin" },
];
