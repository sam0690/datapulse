"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { Select } from "@/components/ui/select";
import { useDocDiff, useDocVersions } from "@/features/docs/hooks";
import { cn } from "@/lib/utils";

/* DOC-7: published versions and a line diff between any two of them. */
export default function Versions() {
  const { slug } = useParams<{ slug: string }>();
  const versions = useDocVersions(slug);
  const nums = versions.data?.map((v) => v.version_no) ?? [];
  const [a, setA] = React.useState<number | null>(null);
  const [b, setB] = React.useState<number | null>(null);
  const from = a ?? nums[1] ?? nums[0];
  const to = b ?? nums[0];

  const diff = useDocDiff(slug, from, to);

  return (
    <>
      <p className="mb-4 text-sm"><Link href={`/pipelines/${slug}/doc`} className="link">Flow doc</Link></p>
      <h1 className="mb-8 text-4xl">Versions</h1>
      <ul className="mb-10 divide-y divide-line border-y border-line text-sm">
        {versions.data?.map((v) => (
          <li key={v.version_no} className="flex flex-wrap gap-3 py-2">
            <span className="w-10 font-mono">v{v.version_no}</span>
            <span className="min-w-0 flex-1">{v.change_summary}</span>
            <span className="text-muted">{v.published_by}, {new Date(v.published_at).toLocaleDateString()}</span>
          </li>
        ))}
        {nums.length === 0 && <li className="py-3 text-muted">Nothing published yet.</li>}
      </ul>
      {nums.length > 1 && (
        <>
          <div className="mb-4 flex gap-4">
            <Select label="From" value={from} onChange={(e) => setA(Number(e.target.value))}>{nums.map((n) => <option key={n} value={n}>v{n}</option>)}</Select>
            <Select label="To" value={to} onChange={(e) => setB(Number(e.target.value))}>{nums.map((n) => <option key={n} value={n}>v{n}</option>)}</Select>
          </div>
          {diff.data && (
            <>
              <p className="mb-2 text-sm text-muted">{diff.data.added} lines added, {diff.data.removed} removed</p>
              <pre className="overflow-x-auto rounded-sm border border-line text-sm" data-testid="diff">
                {diff.data.diff.split("\n").map((ln, i) => (
                  <span key={i} className={cn("block px-3", ln.startsWith("+") && !ln.startsWith("+++") && "bg-ok/10 text-ok", ln.startsWith("-") && !ln.startsWith("---") && "bg-sev1/10 text-sev1", ln.startsWith("@@") && "text-muted")}>{ln || " "}</span>
                ))}
              </pre>
            </>
          )}
          {from === to && <p className="text-muted">Pick two different versions.</p>}
        </>
      )}
    </>
  );
}
