import * as React from "react";

import { cn } from "@/lib/utils";

type Props = React.SelectHTMLAttributes<HTMLSelectElement> & { label: string; error?: string };

/* Native select: free keyboard, a11y and mobile pickers. Same label/error recipe as Field. */
export const Select = React.forwardRef<HTMLSelectElement, Props>(
  ({ label, error, className, children, ...props }, ref) => {
    const id = React.useId();
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <select
          ref={ref}
          id={id}
          aria-invalid={error ? true : undefined}
          className={cn("h-12 rounded-sm border border-ink/30 bg-bg px-3 text-base hover:border-ink", className)}
          {...props}
        >
          {children}
        </select>
        {error && <p className="text-sm text-sev1">{error}</p>}
      </div>
    );
  },
);
Select.displayName = "Select";
