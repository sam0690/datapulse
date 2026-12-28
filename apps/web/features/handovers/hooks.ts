import { useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Handover } from "@/lib/api/types";

import { handoverService } from "./service";

const keys = queryKeys.handovers;

export const useHandover = (id: string) => useQuery({ queryKey: keys.detail(id), queryFn: async () => (await handoverService.get(id)).data ?? null });

/* Submitted to me and not accepted yet. */
export const useIncomingHandovers = () =>
  useQuery({ queryKey: keys.incoming, queryFn: async () => (await handoverService.list({ incoming: true })).data ?? [] });

type ListFilters = { q: string; status: string; shift: string; mine: boolean };

export const useHandoverList = ({ q, status, shift, mine }: ListFilters, myId: string) =>
  useQuery({
    queryKey: keys.list(q, status, shift, mine),
    queryFn: async () =>
      (await handoverService.list({ q: q || undefined, status: (status || undefined) as never, shift: shift || undefined, user_id: mine ? myId : undefined, limit: 50 })).data ?? [],
  });

/* Put a saved handover in the cache and refresh the lists that show it. */
export function useStoreHandover(id: string) {
  const qc = useQueryClient();
  return async (data: Handover) => {
    qc.setQueryData(keys.detail(id), data);
    await qc.invalidateQueries({ queryKey: keys.all });
  };
}
