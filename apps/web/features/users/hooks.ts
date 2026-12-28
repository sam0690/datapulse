import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/lib/api/query-keys";
import type { Role, Schemas } from "@/lib/api/types";

import { userService } from "./service";

export const useUsers = () => useQuery({ queryKey: queryKeys.users, queryFn: async () => (await userService.list()).data ?? [] });

/* Admin only. Each refreshes the list, refused or not, so the controls show what is really saved. */
export function useUserActions() {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: queryKeys.users });
  const setRoles = useMutation({ mutationFn: async (v: { id: string; roles: Role[] }) => userService.setRoles(v.id, v.roles), onSuccess: refresh });
  const setActive = useMutation({ mutationFn: async (v: { id: string; active: boolean }) => userService.update(v.id, { is_active: v.active }), onSuccess: refresh });
  const setUsername = useMutation({ mutationFn: async (v: { id: string; username: string }) => userService.update(v.id, { username: v.username }), onSuccess: refresh });
  return {
    setRoles,
    setUsername,
    setActive,
    async invite(body: Schemas["InviteIn"]) {
      const r = await userService.invite(body);
      if (r.data) refresh();
      return r;
    },
    async remove(id: string) {
      const r = await userService.remove(id);
      refresh();
      return r;
    },
  };
}
