import { useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { PipelineDoc, Schemas } from "@/lib/api/types";

import { assetService, docService } from "./service";

const keys = queryKeys.docs;

export const useDoc = (slug: string) => useQuery({ queryKey: keys.detail(slug), queryFn: async () => (await docService.get(slug)).data ?? null });

export const useDocVersions = (slug: string) =>
  useQuery({ queryKey: keys.versions(slug), queryFn: async () => (await docService.versions(slug)).data ?? [] });

export const useDocVersion = (slug: string, version: number | "live") =>
  useQuery({
    enabled: version !== "live",
    queryKey: keys.version(slug, version),
    queryFn: async () => (await docService.version(slug, version as number)).data ?? null,
  });

export const useDocDiff = (slug: string, from?: number, to?: number) =>
  useQuery({
    enabled: from !== undefined && to !== undefined && from !== to,
    queryKey: keys.diff(slug, from, to),
    queryFn: async () => (await docService.diff(slug, from!, to!)).data ?? null,
  });

/* Stages of a pipeline's flow, for the "failed stage" pickers (DOC-10). Empty until someone defines a flow. */
export const useStages = (ref: string | undefined) =>
  useQuery({
    enabled: !!ref,
    queryKey: keys.stages(ref),
    queryFn: async () => (await docService.get(ref!)).data?.stages.map((s) => ({ id: s.id, name: s.name })) ?? [],
  });

export const useAssets = () => useQuery({ queryKey: keys.assets, queryFn: async () => (await assetService.list()).data ?? [] });

export function useCreateAsset() {
  const qc = useQueryClient();
  return async (body: Schemas["AssetIn"]) => {
    const r = await assetService.create(body);
    if (r.data) await qc.invalidateQueries({ queryKey: keys.assets });
    return r;
  };
}

export function useDocCache(slug: string) {
  const qc = useQueryClient();
  return {
    set: (doc: PipelineDoc) => qc.setQueryData(keys.detail(slug), doc),
    refresh: () => Promise.all([qc.invalidateQueries({ queryKey: keys.detail(slug) }), qc.invalidateQueries({ queryKey: keys.versions(slug) })]),
  };
}
