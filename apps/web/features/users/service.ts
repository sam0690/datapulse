import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";

export const userService = {
  list: () => api.GET(apiPaths.users.list, { params: { query: { limit: 200 } } }),
};
