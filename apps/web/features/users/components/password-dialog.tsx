"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as React from "react";

import { Button } from "@/components/ui/button";

const SECONDS = 120;

/* Side panel for a temporary password. It closes itself so the password does not stay on screen.
   Mount with key={password}: a new password restarts the countdown. */
export function PasswordDialog({ email, password, onClose }: { email: string; password: string; onClose: () => void }) {
  const [left, setLeft] = React.useState(SECONDS);
  const [copied, setCopied] = React.useState(false);

  React.useEffect(() => {
    const end = Date.now() + SECONDS * 1000; // wall clock: background tabs throttle timers
    const t = setInterval(() => setLeft(Math.ceil((end - Date.now()) / 1000)), 500);
    return () => clearInterval(t);
  }, []);
  React.useEffect(() => {
    if (left <= 0) onClose();
  }, [left, onClose]);

  return (
    <Dialog.Root open modal={false} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Content
          onInteractOutside={(e) => e.preventDefault()}
          className="fixed bottom-4 right-4 z-30 grid w-[min(380px,calc(100vw-32px))] gap-3 rounded-lg border border-ink bg-bg p-5"
        >
          <Dialog.Title className="text-xl">One-time password</Dialog.Title>
          <Dialog.Description className="text-sm text-muted">
            For {email}. It is shown once. Send it to them yourself.
          </Dialog.Description>
          <code className="select-all break-all rounded-sm bg-surface p-3 font-mono font-medium">{password}</code>
          <div className="flex items-center gap-3">
            <Button size="sm" onClick={() => void navigator.clipboard.writeText(password).then(() => setCopied(true))}>
              {copied ? "Copied" : "Copy"}
            </Button>
            <Dialog.Close asChild>
              <Button size="sm" variant="secondary">Close</Button>
            </Dialog.Close>
            <span className="ml-auto font-mono text-xs text-muted">
              closes in {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
            </span>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
