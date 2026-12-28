import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Schemas } from "@/lib/api/types";
import { useChannel } from "@/lib/realtime";

import { notificationService } from "./service";

const keys = queryKeys.notifications;

export const useNotificationList = () =>
  useInfiniteQuery({
    queryKey: keys.full,
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => (await notificationService.list({ limit: 30, before: pageParam })).data ?? { items: [], unread_count: 0 },
    getNextPageParam: (p) => (p.items.length === 30 ? p.items[p.items.length - 1].created_at : undefined),
  });

/* The latest few for the bell. A pushed notice refetches; a minute poll covers a dropped socket. */
export function useRecentNotifications(myId: string) {
  const qc = useQueryClient();
  useChannel(`user:${myId}`, () => void qc.invalidateQueries({ queryKey: keys.all }));
  return useQuery({ queryKey: keys.recent, queryFn: async () => (await notificationService.list({ limit: 8 })).data, refetchInterval: 60_000 });
}

export function useMarkRead() {
  const qc = useQueryClient();
  return async (ids: string[], all = false) => {
    await notificationService.markRead(ids, all);
    await qc.invalidateQueries({ queryKey: keys.all });
  };
}

export const useNotificationPreferences = () =>
  useQuery({ queryKey: keys.preferences, queryFn: async () => (await notificationService.preferences()).data ?? [] });

/* The checkbox flips at once; the refetch puts it back if the save failed. */
export function useTogglePreference() {
  const qc = useQueryClient();
  return async (type: string, enabled: boolean) => {
    qc.setQueryData<Schemas["PrefOut"][]>(keys.preferences, (old) => old?.map((p) => (p.type === type ? { ...p, in_app: enabled } : p)));
    await notificationService.setInApp(type, enabled);
    await qc.invalidateQueries({ queryKey: keys.preferences });
  };
}
