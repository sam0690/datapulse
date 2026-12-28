import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";
import type { Role, Schemas } from "@/lib/api/types";

const at = (user_id: string) => ({ params: { path: { user_id } } });

export const userService = {
  list: () => api.GET(apiPaths.users.list, { params: { query: { limit: 200 } } }),
  invite: (body: Schemas["InviteIn"]) => api.POST(apiPaths.users.invite, { body }),
  update: (id: string, body: Schemas["UserPatch"]) => api.PATCH(apiPaths.users.detail, { ...at(id), body }),
  setRoles: (id: string, roles: Role[]) => api.PUT(apiPaths.users.roles, { ...at(id), body: { roles } }),
  resetPassword: (id: string) => api.POST(apiPaths.users.resetPassword, at(id)),
  remove: (id: string) => api.DELETE(apiPaths.users.detail, at(id)),
};
