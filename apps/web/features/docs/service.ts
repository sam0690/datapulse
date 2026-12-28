import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { DocFlowIn, Schemas } from "@/lib/api/types";
import { ifMatch } from "@/lib/api/unwrap";

const at = (ref: string) => ({ params: { path: { ref } } });

/* A plain URL: exports are opened as links or polled, not read as typed JSON. */
const exportUrl = (ref: string, format: "md" | "html" | "pdf", version?: number) =>
  `${apiPaths.docs.export.replace("{ref}", ref)}?format=${format}${version === undefined ? "" : `&version=${version}`}`;

export const docService = {
  get: (ref: string) => api.GET(apiPaths.docs.detail, at(ref)),
  versions: (ref: string) => api.GET(apiPaths.docs.versions, at(ref)),
  version: (ref: string, n: number) => api.GET(apiPaths.docs.version, { params: { path: { ref, n } } }),
  diff: (ref: string, a: number, b: number) => api.GET(apiPaths.docs.diff, { params: { path: { ref, a, b } } }),
  saveFlow: (ref: string, body: DocFlowIn) => api.PUT(apiPaths.docs.flow, { ...at(ref), body }),
  saveOverview: (ref: string, version: number, body: Schemas["DocPatch"]) =>
    api.PUT(apiPaths.docs.detail, { params: { path: { ref }, header: ifMatch(version) }, body }),
  saveDependencies: (ref: string, body: Schemas["DepsIn"]) => api.PUT(apiPaths.docs.dependencies, { ...at(ref), body }),
  submitReview: (ref: string) => api.POST(apiPaths.docs.submitReview, at(ref)),
  publish: (ref: string, change_summary: string) => api.POST(apiPaths.docs.publish, { ...at(ref), body: { change_summary } }),
  exportUrl,
  requestPdf: (ref: string, version: number) => fetch(exportUrl(ref, "pdf", version), { credentials: "include" }),
};

export const assetService = {
  list: () => api.GET(apiPaths.docs.assets, { params: { query: { limit: 200 } } }),
  create: (body: Schemas["AssetIn"]) => api.POST(apiPaths.docs.assets, { body }),
};
