"use client";

import * as React from "react";

import type { Me } from "@/lib/api/types";

const Ctx = React.createContext<Me | null>(null);
export const UserProvider = Ctx.Provider;
export function useMe(): Me {
  const me = React.useContext(Ctx);
  if (!me) throw new Error("useMe outside (app) layout");
  return me;
}
