import * as React from "react";

import { cn } from "@/lib/utils";

/* Visible label above, 48px control, error under its own field, named by aria-describedby. */
type Props = React.InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  error?: string;
};

export const Field = React.forwardRef<HTMLInputElement, Props>(
  ({ label, error, id, className, ...props }, ref) => {
    const uid = React.useId();
    const fid = id ?? uid;
    const eid = `${fid}-error`;
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={fid} className="text-sm font-medium">
          {label}
        </label>
        <input
          ref={ref}
          id={fid}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? eid : undefined}
          className={cn(
            "h-12 rounded-sm border border-ink/30 bg-bg px-4 text-base outline-offset-2 hover:border-ink aria-[invalid=true]:border-sev1",
            className,
          )}
          {...props}
        />
        {error && (
          <p id={eid} className="text-sm text-sev1">
            {error}
          </p>
        )}
      </div>
    );
  },
);
Field.displayName = "Field";
