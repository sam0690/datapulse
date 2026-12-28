import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { PipelineCreate, QueryOf, Schemas } from "@/lib/api/types";
import { ifMatch } from "@/lib/api/unwrap";

export const pipelineService = {
  list: (query: QueryOf<typeof apiPaths.pipelines.list>) => api.GET(apiPaths.pipelines.list, { params: { query } }),
  get: (ref: string) => api.GET(apiPaths.pipelines.detail, { params: { path: { ref } } }),
  stats: (ref: string) => api.GET(apiPaths.pipelines.stats, { params: { path: { ref } } }),
  create: (body: PipelineCreate) => api.POST(apiPaths.pipelines.list, { body }),
  update: (ref: string, version: number, body: Schemas["PipelinePatch"]) =>
    api.PATCH(apiPaths.pipelines.detail, { params: { path: { ref }, header: ifMatch(version) }, body }),
  archive: (ref: string) => api.DELETE(apiPaths.pipelines.detail, { params: { path: { ref } } }),
  restore: (ref: string) => api.POST(apiPaths.pipelines.restore, { params: { path: { ref } } }),
  remove: (ref: string) => api.DELETE(apiPaths.pipelines.permanent, { params: { path: { ref } } }),
  // plain fetch: openapi-fetch would send the form as JSON
  importCsv: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return fetch(apiPaths.pipelines.importCsv, { method: "POST", body, credentials: "include" });
  },
};
