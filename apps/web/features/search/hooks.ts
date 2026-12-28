import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";

import { searchService } from "./service";

export const useSearch = (q: string, enabled: boolean) =>
  useQuery({ queryKey: queryKeys.search(q), enabled, staleTime: 30_000, queryFn: async () => (await searchService.all(q)).data });
