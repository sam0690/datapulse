import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";

export const teamService = {
  list: () => api.GET(apiPaths.teams.list),
};
