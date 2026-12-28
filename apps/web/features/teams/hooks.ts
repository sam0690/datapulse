import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";

import { teamService } from "./service";

export const useTeams = () => useQuery({ queryKey: queryKeys.teams, queryFn: async () => (await teamService.list()).data ?? [] });
