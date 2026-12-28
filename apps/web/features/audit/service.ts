import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { QueryOf } from "@/lib/api/types";

export const auditService = {
  list: (query: QueryOf<typeof apiPaths.audit.list>) => api.GET(apiPaths.audit.list, { params: { query } }),
};
