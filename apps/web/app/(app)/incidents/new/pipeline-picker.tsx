"use client";

import { useQuery } from "@tanstack/react-query";
import * as React from "react";

import { api } from "@/lib/api/client";
import { useDebounced } from "@/lib/hooks";
import { cn } from "@/lib/utils";

export type PickedPipeline = { id: string; name: string };

type Props = {
  value: PickedPipeline | null;
  onChange: (p: PickedPipeline | null) => void;
  error?: string;
};

/* Search box and dropdown in one: opens on focus with the first pipelines, typing searches on the server. */
export const PipelinePicker = React.forwardRef<HTMLInputElement, Props>(({ value, onChange, error }, ref) => {
  const id = React.useId();
  const [text, setText] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const [active, setActive] = React.useState(-1);
  const activeRef = React.useRef<HTMLLIElement>(null);

  const q = value ? "" : text.trim(); // a picked pipeline reopens the whole list
  const dq = useDebounced(q, 250);
  const results = useQuery({
    queryKey: ["pipelines", "picker", "search", dq],
    enabled: open,
    queryFn: async () => {
      const r = await api.GET("/api/v1/pipelines", { params: { query: { q: dq || undefined, limit: 50 } } });
      if (!r.data) throw new Error("Could not load pipelines");
      return r.data;
    },
  });
  // Nothing is pickable until the results match the text, so a quick Enter cannot take a stale row.
  const settled = q === dq;
  const options = settled ? (results.data?.items ?? []) : [];
  const current = open ? options[active] : undefined;

  React.useEffect(() => {
    activeRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [current?.id]);

  const close = () => {
    setOpen(false);
    setActive(-1);
  };
  const pick = (p: PickedPipeline) => {
    onChange({ id: p.id, name: p.name });
    setText("");
    close();
  };

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
      const next = active + (e.key === "ArrowDown" ? 1 : -1);
      setActive(Math.max(0, Math.min(options.length - 1, next)));
    } else if (e.key === "Enter" && open) {
      e.preventDefault(); // never submits the form from an open list
      if (current) pick(current);
    } else if (e.key === "Escape") {
      close();
    }
  }

  const note =
    settled && results.isError
      ? "Could not load pipelines. Try again."
      : !settled || results.isPending
        ? "Searching…"
        : options.length === 0
          ? q ? `No pipeline matches “${q}”.` : "No pipelines yet."
          : results.data?.next_cursor
            ? "More pipelines exist. Type to narrow the list."
            : "";

  return (
    <div className="relative flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        Pipeline
      </label>
      <input
        ref={ref}
        id={id}
        role="combobox"
        autoComplete="off"
        placeholder="Search or pick a pipeline"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={current ? `${id}-${current.id}` : undefined}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className="h-12 rounded-sm border border-ink/30 bg-bg px-4 text-base outline-offset-2 hover:border-ink aria-[invalid=true]:border-sev1"
        value={value ? value.name : text}
        onChange={(e) => {
          onChange(null); // the text no longer names the picked pipeline
          setText(e.target.value);
          setOpen(true);
          setActive(e.target.value.trim() ? 0 : -1);
        }}
        onFocus={(e) => {
          e.target.select();
          setOpen(true);
        }}
        onClick={() => setOpen(true)}
        onBlur={close}
        onKeyDown={onKeyDown}
      />
      {open && (
        <div
          onMouseDown={(e) => e.preventDefault()} // keep focus, or blur closes the list before the click lands
          className="absolute inset-x-0 top-full z-10 mt-1 max-h-72 overflow-auto rounded-sm border border-line bg-bg p-1"
        >
          <ul id={`${id}-list`} role="listbox" aria-label="Matches">
            {options.map((p, i) => (
              <li
                key={p.id}
                id={`${id}-${p.id}`}
                ref={i === active ? activeRef : undefined}
                role="option"
                aria-selected={i === active}
                onMouseMove={() => setActive(i)}
                onClick={() => pick(p)}
                className={cn("flex min-h-11 cursor-pointer items-center gap-3 rounded-sm px-3 text-base", i === active && "bg-surface")}
              >
                <span className="min-w-0 flex-1 truncate">{p.name}</span>
                <span className="shrink-0 text-sm text-muted">{p.criticality}</span>
              </li>
            ))}
          </ul>
          <p aria-live="polite" className={note ? "px-3 py-2 text-sm text-muted" : "sr-only"}>
            {note}
          </p>
        </div>
      )}
      {error && (
        <p id={`${id}-error`} className="text-sm text-sev1">
          {error}
        </p>
      )}
    </div>
  );
});
PipelinePicker.displayName = "PipelinePicker";
