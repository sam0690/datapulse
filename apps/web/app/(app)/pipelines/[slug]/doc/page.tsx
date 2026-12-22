"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { DocMarkdown, headings } from "@/components/docs/doc-markdown";
import { useMe } from "@/components/shell/user-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { hasRole } from "@/lib/roles";

const STATUS = { draft: "Draft", in_review: "In review", published: "Published" } as const;

/* DOC-4/7/8: the generated doc, any published version, exports, and the publish actions. */
export default function DocView() {
  const { slug } = useParams<{ slug: string }>();
  const me = useMe();
  const qc = useQueryClient();
  const [version, setVersion] = React.useState<number | "live">("live");
  const [summary, setSummary] = React.useState("");
  const [msg, setMsg] = React.useState("");

  const doc = useQuery({
    queryKey: ["doc", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}/doc", { params: { path: { ref: slug } } })).data ?? null,
  });
  const versions = useQuery({
    queryKey: ["doc-versions", slug],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}/doc/versions", { params: { path: { ref: slug } } })).data ?? [],
  });
  const picked = useQuery({
    enabled: version !== "live",
    queryKey: ["doc-version", slug, version],
    queryFn: async () => (await api.GET("/api/v1/pipelines/{ref}/doc/versions/{n}", { params: { path: { ref: slug, n: version as number } } })).data ?? null,
  });

  if (!doc.data) return <p className="text-muted">Loading…</p>;
  const d = doc.data;
  const md = version === "live" ? d.rendered_md : (picked.data?.rendered_md ?? "");
  const isLive = version === "live";
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ["doc", slug] }), qc.invalidateQueries({ queryKey: ["doc-versions", slug] })]);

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
    const r =
      path === "publish"
        ? await api.POST("/api/v1/pipelines/{ref}/doc/publish", { params: { path: { ref: slug } }, body: { change_summary: summary } })
        : await api.POST("/api/v1/pipelines/{ref}/doc/submit-review", { params: { path: { ref: slug } } });
    if (r.data) {
      setMsg("");
      setSummary("");
      setVersion("live");
      await refresh();
    } else setMsg(((r.error as { detail?: string })?.detail) ?? "Could not do that.");
  }

  async function pdf() {
    if (version === "live") return;
    for (let i = 0; i < 20; i++) {
      const r = await fetch(`/api/v1/pipelines/${slug}/doc/export?format=pdf&version=${version}`, { credentials: "include" });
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

  const exp = (format: "md" | "html") => `/api/v1/pipelines/${slug}/doc/export?format=${format}${isLive ? "" : `&version=${version}`}`;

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
