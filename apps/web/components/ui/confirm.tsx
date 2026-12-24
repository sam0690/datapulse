"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as React from "react";

import { Button } from "@/components/ui/button";

type Ask = { title: string; body?: string; action: string };
const Ctx = React.createContext<((a: Ask) => Promise<boolean>) | null>(null);

/* The one "are you sure?" for anything that deletes or takes access away:
   const ask = useConfirm(); if (await ask({ title, action })) … */
export function useConfirm() {
  const ask = React.useContext(Ctx);
  if (!ask) throw new Error("useConfirm needs ConfirmProvider");
  return ask;
}

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = React.useState<(Ask & { done: (ok: boolean) => void }) | null>(null);
  const ask = React.useCallback((a: Ask) => new Promise<boolean>((done) => setOpen({ ...a, done })), []);
  const answer = (ok: boolean) => {
    open?.done(ok);
    setOpen(null);
  };
  return (
    <Ctx.Provider value={ask}>
      {children}
      <Dialog.Root open={!!open} onOpenChange={(o) => !o && answer(false)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/30" />
          {/* Radix focuses the first control, so Enter on a fresh dialog cancels */}
          <Dialog.Content
            {...(open?.body ? {} : { "aria-describedby": undefined })}
            className="fixed left-1/2 top-32 z-40 grid w-[min(440px,calc(100vw-32px))] -translate-x-1/2 gap-3 rounded-lg border border-line bg-bg p-6"
          >
            <Dialog.Title className="text-xl">{open?.title}</Dialog.Title>
            {open?.body && <Dialog.Description className="text-sm text-muted">{open.body}</Dialog.Description>}
            <div className="mt-3 flex justify-end gap-3">
              <Button size="sm" variant="secondary" onClick={() => answer(false)}>Cancel</Button>
              <Button size="sm" onClick={() => answer(true)}>{open?.action}</Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </Ctx.Provider>
  );
}
