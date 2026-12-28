import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { Schemas } from "@/lib/api/types";

export const shiftService = {
  list: (from: Date, to: Date) => api.GET(apiPaths.shifts.list, { params: { query: { from: from.toISOString(), to: to.toISOString() } } }),
  current: () => api.GET(apiPaths.shifts.current),
  assign: (shift_id: string, body: Schemas["AssignmentsIn"]) => api.PUT(apiPaths.shifts.assignments, { params: { path: { shift_id } }, body }),
};

export const shiftTemplateService = {
  list: () => api.GET(apiPaths.shifts.templates),
  create: (body: Schemas["TemplateIn"]) => api.POST(apiPaths.shifts.templates, { body }),
  update: (template_id: string, body: Schemas["TemplatePatch"]) => api.PATCH(apiPaths.shifts.template, { params: { path: { template_id } }, body }),
  remove: (template_id: string) => api.DELETE(apiPaths.shifts.template, { params: { path: { template_id } } }),
};
