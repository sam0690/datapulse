import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { Schemas } from "@/lib/api/types";

export const causeService = {
  list: () => api.GET(apiPaths.causes.list),
  adminList: () => api.GET(apiPaths.causes.adminList),
  create: (body: Schemas["CauseIn"]) => api.POST(apiPaths.causes.adminList, { body }),
  setActive: (cause_id: number, is_active: boolean) => api.PATCH(apiPaths.causes.adminDetail, { params: { path: { cause_id } }, body: { is_active } }),
};
