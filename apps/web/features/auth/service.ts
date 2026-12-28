import { api } from "@/lib/api/client";
import { apiPaths } from "@/lib/api/paths";

const post = (path: string, body?: unknown) =>
  fetch(path, {
    method: "POST",
    credentials: "include",
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });

/* Session calls use plain fetch: the typed client answers a 401 by refreshing the session, which makes no sense here. */
export const authService = {
  /* The API field is called email but takes a roster username too. */
  login: (login: string, password: string) => post(apiPaths.auth.login, { email: login, password }),
  logout: () => post(apiPaths.auth.logout),
  refresh: () => post(apiPaths.auth.refresh),
  changePassword: (current_password: string, new_password: string) => api.POST(apiPaths.auth.password, { body: { current_password, new_password } }),
};
