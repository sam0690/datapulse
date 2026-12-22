"use client";

import * as React from "react";

import type { Me } from "@/lib/api/types";

const Ctx = React.createContext<Me | null>(null);
/* A component, not Ctx.Provider itself: server layouts cannot render a client-module context object. */
export function UserProvider({ me, children }: { me: Me; children: React.ReactNode }) {
  return <Ctx.Provider value={me}>{children}</Ctx.Provider>;
}
export function useMe(): Me {
  const me = React.useContext(Ctx);
  if (!me) throw new Error("useMe outside (app) layout");
  return me;
}
