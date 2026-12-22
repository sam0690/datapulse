import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api/client";

/* Stages of a pipeline's flow, for the "failed stage" pickers (DOC-10). Empty until someone defines a flow. */
export const useStages = (ref: string | undefined) =>
  useQuery({
    enabled: !!ref,
    queryKey: ["doc-stages", ref],
    queryFn: async () =>
      (await api.GET("/api/v1/pipelines/{ref}/doc", { params: { path: { ref: ref! } } })).data?.stages.map((s) => ({ id: s.id, name: s.name })) ?? [],
  });
