import { useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Schemas } from "@/lib/api/types";

import { causeService } from "./service";

const keys = queryKeys.causes;

/* Active categories, for the resolve and root cause forms. Kept until an admin changes them. */
export const useCauses = () => useQuery({ queryKey: keys.active, queryFn: async () => (await causeService.list()).data ?? [], staleTime: Infinity });

/* Every category with its use count, retired ones included. */
export const useAdminCauses = () => useQuery({ queryKey: keys.admin, queryFn: async () => (await causeService.adminList()).data ?? [] });

export function useCauseActions() {
  const qc = useQueryClient();
  const refresh = (data: unknown) => {
    qc.setQueryData(keys.admin, data);
    void qc.invalidateQueries({ queryKey: keys.active });
  };
  return {
    async create(body: Schemas["CauseIn"]) {
      const r = await causeService.create(body);
      if (r.data) refresh(r.data);
      return r;
    },
    async setActive(id: number, active: boolean) {
      const r = await causeService.setActive(id, active);
      if (r.data) refresh(r.data);
      return r;
    },
  };
}
