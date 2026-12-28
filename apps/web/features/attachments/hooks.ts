import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Attachment, Incident } from "@/lib/api/types";

import { attachmentService } from "./service";

const keys = queryKeys.attachments;

export const useAttachments = (incidentId: string) =>
  useQuery({
    queryKey: keys.list(incidentId),
    queryFn: async () => (await attachmentService.list(incidentId)).data ?? [],
    refetchInterval: (q) => (q.state.data?.some((a) => a.scan_status === "pending") ? 3000 : false), // wait for the worker's check
  });

export const useThumbnail = (a: Attachment) =>
  useQuery({
    queryKey: keys.thumb(a.id),
    enabled: a.has_thumbnail && a.scan_status === "clean",
    staleTime: 4 * 60_000,
    queryFn: async () => (await attachmentService.thumb(a.id)).data?.url,
  });

export function useAttachmentActions(inc: Incident) {
  const qc = useQueryClient();
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: keys.list(inc.id) });
    void qc.invalidateQueries({ queryKey: queryKeys.incidents.timeline(inc.key) });
  };
  const remove = useMutation({ mutationFn: async (id: string) => attachmentService.remove(id), onSuccess: refresh });
  return { refresh, remove };
}
