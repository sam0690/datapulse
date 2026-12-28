import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { QueryOf, Schemas } from "@/lib/api/types";
import { ifMatch } from "@/lib/api/unwrap";

const at = (key: string) => ({ params: { path: { key } } });

export const boardService = {
  list: () => api.GET(apiPaths.boards.list),
  get: (ref: string) => api.GET(apiPaths.boards.detail, { params: { path: { ref } } }),
  view: (ref: string) => api.GET(apiPaths.boards.view, { params: { path: { ref } } }),
  statuses: (ref: string) => api.GET(apiPaths.boards.statuses, { params: { path: { ref } } }),
  create: (body: Schemas["BoardCreate"]) => api.POST(apiPaths.boards.list, { body }),
};

export const taskService = {
  list: (query: QueryOf<typeof apiPaths.tasks.list>) => api.GET(apiPaths.tasks.list, { params: { query } }),
  get: (key: string) => api.GET(apiPaths.tasks.detail, at(key)),
  create: (body: Schemas["TaskCreate"]) => api.POST(apiPaths.tasks.list, { body }),
  update: (key: string, version: number, body: Schemas["TaskPatch"]) =>
    api.PATCH(apiPaths.tasks.detail, { params: { path: { key }, header: ifMatch(version) }, body }),
  bulkUpdate: (body: Schemas["BulkIn"]) => api.POST(apiPaths.tasks.bulk, { body }),
  move: (key: string, body: Schemas["MoveIn"]) => api.POST(apiPaths.tasks.move, { ...at(key), body }),
  remove: (key: string) => api.DELETE(apiPaths.tasks.detail, at(key)),

  watch: (key: string) => api.PUT(apiPaths.tasks.watch, at(key)),
  unwatch: (key: string) => api.DELETE(apiPaths.tasks.watch, at(key)),

  addIncident: (key: string, incident_key: string) => api.POST(apiPaths.tasks.incidents, { ...at(key), body: { incident_key } }),
  removeIncident: (key: string, incident_key: string) => api.DELETE(apiPaths.tasks.incident, { params: { path: { key, incident_key } } }),
  addLink: (key: string, body: Schemas["app__modules__tasks__schemas__LinkIn"]) => api.POST(apiPaths.tasks.links, { ...at(key), body }),
  removeLink: (key: string, link_id: string) => api.DELETE(apiPaths.tasks.link, { params: { path: { key, link_id } } }),

  timeline: (key: string) => api.GET(apiPaths.tasks.timeline, at(key)),
  addComment: (key: string, body: string) => api.POST(apiPaths.tasks.comments, { ...at(key), body: { body } }),
  removeComment: (key: string, comment_id: string) => api.DELETE(apiPaths.tasks.comment, { params: { path: { key, comment_id } } }),
};
