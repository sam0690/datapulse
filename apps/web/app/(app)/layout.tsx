import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { AppHeader } from "@/components/shell/app-header";
import { UserProvider } from "@/components/shell/user-context";
import { apiPaths } from "@/lib/api/paths";
import type { Me } from "@/lib/api/types";

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export default async function AppLayout({ children, modal }: { children: React.ReactNode; modal: React.ReactNode }) {
  const path = (await headers()).get("x-pathname") ?? "/";
  const res = await fetch(`${API}${apiPaths.auth.me}`, {
    headers: { cookie: (await cookies()).toString() },
    cache: "no-store",
  }).catch(() => null);
  if (res?.status === 401) redirect(`/refresh?next=${encodeURIComponent(path)}`);
  // An unreachable API must fail loudly: sending it to /refresh (which goes through Caddy) loops forever.
  if (!res?.ok) throw new Error(`auth/me failed: ${res?.status ?? "API unreachable"}`);
  const me = (await res.json()) as Me;
  if (me.must_change_password) redirect("/change-password");

  return (
    <UserProvider me={me}>
      <AppHeader />
      <div className="md:pl-[var(--side)]">
        <main id="top" className="wrap pb-24 pt-[calc(var(--nav)+32px)]">
          {children}
        </main>
      </div>
      {modal}
    </UserProvider>
  );
}
