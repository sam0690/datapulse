import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Pipeline, PipelineCreate, Schemas } from "@/lib/api/types";

import { pipelineService } from "./service";

const keys = queryKeys.pipelines;

export const usePipeline = (slug: string) =>
  useQuery({ queryKey: keys.detail(slug), queryFn: async () => (await pipelineService.get(slug)).data });

export const usePipelineStats = (slug: string) =>
  useQuery({ queryKey: keys.stats(slug), queryFn: async () => (await pipelineService.stats(slug)).data });

/* The registry page: filtered, 50 at a time. */
export const usePipelineList = (q: string, criticality: string, archived: boolean) =>
  useInfiniteQuery({
    queryKey: keys.list(q, criticality, archived),
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const r = await pipelineService.list({ q: q || undefined, criticality: criticality || undefined, include_archived: archived, limit: 50, cursor: pageParam });
      if (!r.data) throw new Error("Could not load pipelines");
      return r.data;
    },
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });

/* First 200 live pipelines, for plain dropdowns and filters. */
export const usePipelineOptions = () =>
  useQuery({ queryKey: keys.picker, queryFn: async () => (await pipelineService.list({ limit: 200 })).data?.items ?? [] });

/* Server search behind the combobox. */
export const usePipelineSearch = (q: string, enabled: boolean) =>
  useQuery({
    queryKey: keys.pickerSearch(q),
    enabled,
    queryFn: async () => {
      const r = await pipelineService.list({ q: q || undefined, limit: 50 });
      if (!r.data) throw new Error("Could not load pipelines");
      return r.data;
    },
  });

/* The pipeline named in a "Log again" link. */
export const usePipelinePrefill = (id: string) =>
  useQuery({ queryKey: keys.prefill(id), enabled: !!id, queryFn: async () => (await pipelineService.get(id)).data ?? null });

export function useArchivePipeline(slug: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (archive: boolean) => (archive ? pipelineService.archive(slug) : pipelineService.restore(slug)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.detail(slug) });
      void qc.invalidateQueries({ queryKey: keys.all });
    },
  });
}

/* Writers that hand the raw answer back, so the caller can word its own message. */
export function usePipelineActions() {
  const qc = useQueryClient();
  return {
    async save(body: PipelineCreate & Schemas["PipelinePatch"], existing?: Pipeline) {
      const r = existing ? await pipelineService.update(existing.slug, existing.version, body) : await pipelineService.create(body);
      if (r.data) {
        await qc.invalidateQueries({ queryKey: keys.all });
        await qc.invalidateQueries({ queryKey: keys.detail(r.data.slug) });
      }
      return r;
    },
    remove: pipelineService.remove,
    // not this pipeline's own queries: its page is still on screen and would flash "not found"
    refreshAfterRemove: (slug: string) => void qc.invalidateQueries({ predicate: (q) => q.queryKey[1] !== slug }),
    async importCsv(file: File) {
      const r = await pipelineService.importCsv(file);
      if (r.ok) void qc.invalidateQueries({ queryKey: keys.all });
      return r;
    },
  };
}
