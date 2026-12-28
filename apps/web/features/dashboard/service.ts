import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { QueryOf } from "@/lib/api/types";

const p = apiPaths.dashboard;

export const dashboardService = {
  summary: (query: QueryOf<typeof p.summary>) => api.GET(p.summary, { params: { query } }),
  tasks: (query: QueryOf<typeof p.tasks>) => api.GET(p.tasks, { params: { query } }),
  trends: (query: QueryOf<typeof p.trends>) => api.GET(p.trends, { params: { query } }),
  topPipelines: (query: QueryOf<typeof p.topPipelines>) => api.GET(p.topPipelines, { params: { query } }),
  rootCauses: (query: QueryOf<typeof p.rootCauses>) => api.GET(p.rootCauses, { params: { query } }),
};
