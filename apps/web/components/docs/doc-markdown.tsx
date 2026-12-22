"use client";

import * as React from "react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import { Mermaid } from "./mermaid";

export const slug = (s: string) =>
  s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

const text = (n: React.ReactNode): string =>
  typeof n === "string" ? n : Array.isArray(n) ? n.map(text).join("") : React.isValidElement(n) ? text((n.props as { children?: React.ReactNode }).children) : "";

/* The doc as generated markdown: mermaid blocks become diagrams, h2/h3 get anchors for the contents list.
   Still sanitised (PRD §12): the generator interpolates user text. */
export function DocMarkdown({ children, onStageClick }: { children: string; onStageClick?: (label: string) => void }) {
  return (
    <div className="doc space-y-3 [&_a]:text-action [&_a]:underline [&_blockquote]:border-l-2 [&_blockquote]:border-sev2 [&_blockquote]:pl-4 [&_code]:rounded-sm [&_code]:bg-surface [&_code]:px-1 [&_code]:font-mono [&_code]:text-[0.9em] [&_h1]:text-3xl [&_h2]:mt-10 [&_h2]:border-t [&_h2]:border-line [&_h2]:pt-6 [&_h2]:text-2xl [&_h3]:mt-6 [&_h3]:text-lg [&_li]:ml-5 [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded-sm [&_pre]:bg-surface [&_pre]:p-3 [&_pre_code]:bg-transparent [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-line [&_td]:px-3 [&_td]:py-1.5 [&_th]:border [&_th]:border-line [&_th]:px-3 [&_th]:py-1.5 [&_th]:text-left [&_ul]:list-disc">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeSanitize]}
        components={{
          h2: ({ children: c }) => <h2 id={slug(text(c))}>{c}</h2>,
          h3: ({ children: c }) => <h3 id={slug(text(c))}>{c}</h3>,
          pre: ({ children: c }) => {
            const code = React.Children.toArray(c)[0] as React.ReactElement<{ className?: string; children?: React.ReactNode }> | undefined;
            if (code?.props?.className === "language-mermaid") return <Mermaid source={text(code.props.children).trim()} onNodeClick={onStageClick} />;
            return <pre>{c}</pre>;
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

/* Level-2 headings, in order, for the sticky contents list. */
export const headings = (md: string) =>
  [...md.matchAll(/^## (.+)$/gm)].map((m) => ({ title: m[1], id: slug(m[1]) }));
