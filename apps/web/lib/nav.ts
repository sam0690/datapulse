/* One list drives the header, the mobile sheet and the command palette. Modules join as phases land. */
export const NAV = [{ label: "Pipelines", href: "/pipelines" }] as const;
export type NavItem = (typeof NAV)[number];
