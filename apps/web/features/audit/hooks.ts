import { useInfiniteQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";

import { auditService } from "./service";

/* Newest first, paged by id. */
export const useAuditLog = (action: string, entity: string) =>
  useInfiniteQuery({
    queryKey: queryKeys.audit(action, entity),
    initialPageParam: undefined as number | undefined,
    queryFn: async ({ pageParam }) =>
      (await auditService.list({ action: action || undefined, entity_type: entity || undefined, before: pageParam, limit: 50 })).data ?? { items: [], next_before: null },
    getNextPageParam: (p) => p.next_before ?? undefined,
  });
