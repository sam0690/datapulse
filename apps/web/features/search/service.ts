import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";

export const searchService = {
  all: (q: string) => api.GET(apiPaths.search.all, { params: { query: { q } } }),
};
