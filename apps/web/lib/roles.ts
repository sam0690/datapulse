import type { Role } from "@/lib/api/types";

export const ROLES: Role[] = ["viewer", "monitor", "engineer", "lead", "admin"];

/* Mirrors the API ladder (app/core/rbac.py). The UI only hides things; the API enforces. */
export const hasRole = (roles: string[], minimum: Role) =>
  Math.max(-1, ...roles.map((r) => ROLES.indexOf(r as Role))) >= ROLES.indexOf(minimum);
