import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { QueryOf, Schemas } from "@/lib/api/types";
import { ifMatch } from "@/lib/api/unwrap";

const at = (hid: string) => ({ params: { path: { hid } } });

export const handoverService = {
  list: (query: QueryOf<typeof apiPaths.handovers.list>) => api.GET(apiPaths.handovers.list, { params: { query } }),
  get: (id: string) => api.GET(apiPaths.handovers.detail, at(id)),
  startDraft: (shift_instance_id: string) => api.POST(apiPaths.handovers.draft, { body: { shift_instance_id } }),
  save: (id: string, version: number, body: Schemas["HandoverPatch"]) =>
    api.PUT(apiPaths.handovers.detail, { params: { path: { hid: id }, header: ifMatch(version) }, body }),
  submit: (id: string) => api.POST(apiPaths.handovers.submit, at(id)),
  acknowledge: (id: string, accepted_item_ids: string[]) => api.POST(apiPaths.handovers.acknowledge, { ...at(id), body: { accepted_item_ids } }),
  requestClarification: (id: string, comment: string) => api.POST(apiPaths.handovers.requestClarification, { ...at(id), body: { comment } }),
  addComment: (id: string, body: string) => api.POST(apiPaths.handovers.comments, { ...at(id), body: { body } }),
};
