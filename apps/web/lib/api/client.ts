import createClient from "openapi-fetch";

import { apiPaths } from "./paths";
import type { paths } from "./schema";

/* Same-origin: cookies ride along. On a 401 we rotate the refresh token once and retry. */
let refreshing: Promise<boolean> | null = null;
const refresh = () =>
  (refreshing ??= fetch(apiPaths.auth.refresh, { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .finally(() => (refreshing = null)));

const apiFetch: typeof fetch = async (input, init) => {
  const retry = input instanceof Request ? input.clone() : null;
  let res = await fetch(input, { ...init, credentials: "include" });
  if (res.status === 401 && typeof window !== "undefined" && (await refresh())) {
    res = await fetch(retry ?? input, { ...init, credentials: "include" });
  }
  return res;
};

export const api = createClient<paths>({ baseUrl: "", fetch: apiFetch });
