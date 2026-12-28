"use client";

import * as React from "react";

let seq = 0;

/* Renders Mermaid source to SVG in the browser. The library is loaded on demand: only doc pages pay for it.
   `strict` mode sanitises labels, so stage names typed by users cannot inject markup. */
export function Mermaid({ source, onNodeClick }: { source: string; onNodeClick?: (label: string) => void }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const [failed, setFailed] = React.useState(false);
  const cb = React.useRef(onNodeClick);
  cb.current = onNodeClick;

  React.useEffect(() => {
    let live = true;
    (async () => {
      try {
        const { default: mermaid } = await import("mermaid");
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", flowchart: { curve: "basis" }, fontFamily: "inherit" });
        const { svg } = await mermaid.render(`mmd-${++seq}`, source);
        if (!live || !ref.current) return;
        ref.current.innerHTML = svg;
        ref.current.querySelectorAll<SVGGElement>("g.node").forEach((n) => {
          n.style.cursor = "pointer";
          n.addEventListener("click", () => cb.current?.((n.textContent ?? "").trim()));
        });
        setFailed(false);
      } catch {
        if (live) setFailed(true);
      }
    })();
    return () => {
      live = false;
    };
  }, [source]);

  if (failed) return <pre className="overflow-x-auto rounded-sm bg-surface p-3 text-sm">{source}</pre>;
  return <div ref={ref} role="img" aria-label="Flow diagram" className="overflow-x-auto py-2" data-testid="flow-diagram" />;
}
