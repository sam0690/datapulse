import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";

export const notificationService = {
  list: (query: { limit: number; before?: string }) => api.GET(apiPaths.notifications.list, { params: { query } }),
  markRead: (ids: string[], all = false) => api.POST(apiPaths.notifications.read, { body: { ids, all } }),
  preferences: () => api.GET(apiPaths.notifications.preferences),
  setInApp: (type: string, enabled: boolean) => api.PUT(apiPaths.notifications.preferences, { body: [{ type, channel: "in_app", enabled }] }),
};
