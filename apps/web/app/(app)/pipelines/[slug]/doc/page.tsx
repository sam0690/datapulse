"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { DocMarkdown, headings } from "@/features/docs/components/doc-markdown";
import { useDoc, useDocCache, useDocVersion, useDocVersions } from "@/features/docs/hooks";
import { docService } from "@/features/docs/service";
import { problemDetail } from "@/lib/api/unwrap";
import { hasRole } from "@/lib/roles";

const STATUS = { draft: "Draft", in_review: "In review", published: "Published" } as const;

/* DOC-4/7/8: the generated doc, any published version, exports, and the publish actions. */
export default function DocView() {
  const { slug } = useParams<{ slug: string }>();
  const me = useMe();
  const { refresh } = useDocCache(slug);
  const [version, setVersion] = React.useState<number | "live">("live");
  const [summary, setSummary] = React.useState("");
  const [msg, setMsg] = React.useState("");

  const doc = useDoc(slug);
  const versions = useDocVersions(slug);
  const picked = useDocVersion(slug, version);

  if (!doc.data) return <p className="text-muted">Loading…</p>;
  const d = doc.data;
  const md = version === "live" ? d.rendered_md : (picked.data?.rendered_md ?? "");
  const isLive = version === "live";

  /* A diagram node reads "<stage name><type>": jump to the stage section whose name it starts with. */
  const jump = (label: string) => {
    const l = label.toLowerCase();
    const hit = [...document.querySelectorAll<HTMLElement>(".doc h3")]
      .map((el) => ({ el, name: (el.textContent ?? "").toLowerCase().replace(/^4\.\d+\s+/, "") }))
      .filter((h) => h.name && l.startsWith(h.name))
      .sort((x, y) => y.name.length - x.name.length)[0];
    hit?.el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  async function act(path: "submit-review" | "publish") {
    const r = path === "publish" ? await docService.publish(slug, summary) : await docService.submitReview(slug);
    if (r.data) {
      setMsg("");
      setSummary("");
      setVersion("live");
      await refresh();
    } else setMsg(problemDetail(r.error, "Could not do that."));
  }

  async function pdf() {
    if (version === "live") return;
    for (let i = 0; i < 20; i++) {
      const r = await docService.requestPdf(slug, version);
      const body = await r.json();
      if (body.status === "ready") {
        window.location.assign(body.url);
        return;
      }
      setMsg("Preparing the PDF…");
      await new Promise((res) => setTimeout(res, 3000));
    }
    setMsg("The PDF is taking longer than usual. Try again in a minute.");
  }

  const exp = (format: "md" | "html") => docService.exportUrl(slug, format, version === "live" ? undefined : version);

  return (
    <>
      <p className="mb-4 text-sm"><Link href={`/pipelines/${slug}`} className="link">{d.pipeline_name}</Link></p>
      <div className="mb-8 flex flex-wrap items-center gap-3">
        <h1 className="text-4xl">Flow doc</h1>
        <Badge tone={d.status === "published" ? "ok" : "muted"}>{STATUS[d.status]}</Badge>
        {d.needs_review && <Badge tone="P1">Needs review</Badge>}
        <div className="ml-auto flex flex-wrap items-end gap-2">
          <Select label="Version" value={String(version)} onChange={(e) => setVersion(e.target.value === "live" ? "live" : Number(e.target.value))} className="h-9 text-sm">
            <option value="live">{d.status === "published" ? `Live (v${d.current_version})` : "Working draft"}</option>
            {versions.data?.map((v) => <option key={v.version_no} value={v.version_no}>v{v.version_no}: {v.change_summary}</option>)}
          </Select>
          <Button asChild size="sm" variant="secondary"><a href={exp("md")}>Markdown</a></Button>
          <Button asChild size="sm" variant="secondary"><a href={exp("html")}>HTML</a></Button>
          <Button size="sm" variant="secondary" disabled={isLive} title={isLive ? "Pick a published version" : undefined} onClick={pdf}>PDF</Button>
          {hasRole(me.roles, "monitor") && <Button asChild size="sm"><Link href={`/pipelines/${slug}/doc/edit`}>Edit</Link></Button>}
          {(versions.data?.length ?? 0) > 1 && <Link href={`/pipelines/${slug}/doc/versions`} className="link self-center text-sm">Compare versions</Link>}
        </div>
      </div>

      <div className="grid gap-12 lg:grid-cols-[220px_1fr]">
        <nav aria-label="Contents" className="hidden lg:block">
          <ul className="sticky top-24 grid gap-2 text-sm">
            {headings(md).map((h) => (
              <li key={h.id}><a className="link" href={`#${h.id}`}>{h.title}</a></li>
            ))}
          </ul>
        </nav>
        <article className="min-w-0 max-w-3xl">
          {md ? <DocMarkdown onStageClick={jump}>{md}</DocMarkdown> : <p className="text-muted">Loading…</p>}
        </article>
      </div>

      {isLive && d.status !== "published" && (
        <section aria-label="Review and publish" className="mt-12 grid max-w-xl gap-3 border-t border-line pt-6">
          {d.status === "draft" && hasRole(me.roles, "monitor") && <div><Button variant="secondary" onClick={() => act("submit-review")}>Send for review</Button></div>}
          {hasRole(me.roles, "engineer") && (
            <>
              <Field label="What changed" value={summary} onChange={(e) => setSummary(e.target.value)} />
              <div><Button disabled={!summary.trim()} onClick={() => act("publish")}>Publish v{d.current_version + 1}</Button></div>
            </>
          )}
          <p role="status" className="text-sm text-sev1">{msg}</p>
        </section>
      )}
      {(isLive ? d.status === "published" : true) && msg && <p role="status" className="mt-4 text-sm text-muted">{msg}</p>}
    </>
  );
}
