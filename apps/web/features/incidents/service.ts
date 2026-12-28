import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { QueryOf, Schemas } from "@/lib/api/types";
import { ifMatch } from "@/lib/api/unwrap";

const at = (key: string) => ({ params: { path: { key } } });
const locked = (key: string, version: number) => ({ params: { path: { key }, header: ifMatch(version) } });

export const incidentService = {
  list: (query: QueryOf<typeof apiPaths.incidents.list>) => api.GET(apiPaths.incidents.list, { params: { query } }),
  get: (key: string) => api.GET(apiPaths.incidents.detail, at(key)),
  // the same idempotency key on a retry logs the incident once
  create: (body: Schemas["IncidentCreate"], idempotencyKey: string) =>
    api.POST(apiPaths.incidents.list, { headers: { "Idempotency-Key": idempotencyKey }, body }),
  update: (key: string, version: number, body: Schemas["IncidentPatch"]) => api.PATCH(apiPaths.incidents.detail, { ...locked(key, version), body }),
  remove: (key: string) => api.DELETE(apiPaths.incidents.detail, at(key)),
  transition: (key: string, version: number, body: Schemas["TransitionIn"]) => api.POST(apiPaths.incidents.transition, { ...locked(key, version), body }),
  reuseFix: (key: string, version: number, overwrite: boolean) => api.POST(apiPaths.incidents.reuseFix, { ...locked(key, version), body: { overwrite } }),
  similar: (body: Schemas["SimilarIn"]) => api.POST(apiPaths.incidents.similar, { body }),

  watch: (key: string) => api.PUT(apiPaths.incidents.watch, at(key)),
  unwatch: (key: string) => api.DELETE(apiPaths.incidents.watch, at(key)),

  timeline: (key: string) => api.GET(apiPaths.incidents.timeline, at(key)),
  addComment: (key: string, body: string) => api.POST(apiPaths.incidents.comments, { ...at(key), body: { body } }),
  removeComment: (key: string, comment_id: string) => api.DELETE(apiPaths.incidents.comment, { params: { path: { key, comment_id } } }),

  links: (key: string) => api.GET(apiPaths.incidents.links, at(key)),
  addLink: (key: string, body: Schemas["app__modules__incidents__schemas__LinkIn"]) => api.POST(apiPaths.incidents.links, { ...at(key), body }),
  removeLink: (key: string, link_id: string) => api.DELETE(apiPaths.incidents.link, { params: { path: { key, link_id } } }),
  family: (key: string) => api.GET(apiPaths.incidents.family, at(key)),

  tasks: (key: string) => api.GET(apiPaths.incidents.tasks, at(key)),
  addFollowUpTask: (key: string, title: string | null) => api.POST(apiPaths.incidents.followUpTask, { ...at(key), body: { title } }),
};
