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
} as const;
