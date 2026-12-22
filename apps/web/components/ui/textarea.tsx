import * as React from "react";

import { cn } from "@/lib/utils";

type Props = React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string; hint?: string };

export const Textarea = React.forwardRef<HTMLTextAreaElement, Props>(
  ({ label, error, hint, className, ...props }, ref) => {
    const id = React.useId();
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <textarea
          ref={ref}
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-e` : undefined}
          className={cn(
            "min-h-24 rounded-sm border border-ink/30 bg-bg p-3 text-base hover:border-ink aria-[invalid=true]:border-sev1",
            className,
          )}
          {...props}
        />
        {hint && !error && <p className="text-sm text-muted">{hint}</p>}
        {error && (
          <p id={`${id}-e`} className="text-sm text-sev1">
            {error}
          </p>
        )}
      </div>
    );
  },
);
Textarea.displayName = "Textarea";
