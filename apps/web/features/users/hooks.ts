import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";

import { userService } from "./service";

export const useUsers = () => useQuery({ queryKey: queryKeys.users, queryFn: async () => (await userService.list()).data ?? [] });
