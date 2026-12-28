/* Every React Query key. Invalidating a key also refreshes the longer keys that start with it, so
   `pipelines.all` covers each list and picker. Singular and plural roots are separate on purpose. */
export const queryKeys = {
  users: ["users"],
  teams: ["teams"],
  pipelines: {
    all: ["pipelines"],
    list: (q: string, criticality: string, archived: boolean) => ["pipelines", q, criticality, archived],
    picker: ["pipelines", "picker"],
    pickerSearch: (q: string) => ["pipelines", "picker", "search", q],
    prefill: (id: string | null) => ["pipelines", "prefill", id],
    detail: (slug: string) => ["pipeline", slug],
    stats: (slug: string) => ["pipeline-stats", slug],
  },
  docs: {
    detail: (slug: string) => ["doc", slug],
    versions: (slug: string) => ["doc-versions", slug],
    version: (slug: string, version: number | "live") => ["doc-version", slug, version],
    diff: (slug: string, from?: number, to?: number) => ["doc-diff", slug, from, to],
    stages: (ref?: string) => ["doc-stages", ref],
    assets: ["assets"],
  },
  incidents: {
    all: ["incidents"],
    list: (...filters: (string | boolean)[]) => ["incidents", ...filters],
    detail: (key: string) => ["incident", key],
    timeline: (key: string) => ["incident-timeline", key],
    links: (key: string) => ["incident-links", key],
    family: (key: string, count?: number) => (count === undefined ? ["incident-family", key] : ["incident-family", key, count]),
    tasks: (key: string) => ["incident-tasks", key],
    similar: (pipelineId: string, error: string, title: string) => ["similar", pipelineId, error, title],
  },
  attachments: {
    list: (entityId: string) => ["incident-attachments", entityId],
    thumb: (id: string) => ["att-thumb", id],
  },
  causes: { active: ["causes"], admin: ["admin-causes"] },
  boards: ["boards"],
  board: {
    all: ["board"],
    view: (ref: string) => ["board", ref],
    info: (ref: string) => ["board-info", ref],
    statuses: (ref: string) => ["board-statuses", ref],
  },
  tasks: {
    all: ["tasks"],
    list: (...filters: (string | boolean)[]) => ["tasks", ...filters],
    mine: ["tasks", "mine"],
    details: ["task"],
    detail: (key: string) => ["task", key],
    timelines: ["task-timeline"],
    timeline: (key: string) => ["task-timeline", key],
  },
} as const;
