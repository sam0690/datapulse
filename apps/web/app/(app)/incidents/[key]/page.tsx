"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";

import { useMe } from "@/components/shell/user-context";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { SeverityBadge, StatusPill } from "@/components/ui/pills";
import { Tabs } from "@/components/ui/tabs";
import { AttachmentsTab } from "@/features/attachments/components/attachments-tab";
import { LinkedTab } from "@/features/incidents/components/linked-tab";
import { OverviewTab } from "@/features/incidents/components/overview-tab";
import { ResolvePanel } from "@/features/incidents/components/resolve-panel";
import { RootCauseTab } from "@/features/incidents/components/rootcause-tab";
import { SlaTimers } from "@/features/incidents/components/sla-timers";
import { TimelineTab } from "@/features/incidents/components/timeline-tab";
import { useDeleteIncident, useIncident, useIncidentActions, useWatchIncident } from "@/features/incidents/hooks";
import { problemDetail } from "@/lib/api/unwrap";
import { TRANSITION_LABEL } from "@/lib/incidents";
import { hasRole } from "@/lib/roles";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "cause", label: "Root cause and fix" },
  { id: "timeline", label: "Timeline" },
  { id: "linked", label: "Linked" },
  { id: "attachments", label: "Attachments" },
] as const;
type TabId = (typeof TABS)[number]["id"];

export default function IncidentPage() {
  const { key } = useParams<{ key: string }>();
  const q = useIncident(key);
  if (q.isPending) return <p className="text-muted">Loading…</p>;
  if (q.isError) return <p className="text-sev1">Could not load the incident. Reload to try again.</p>;
  if (!q.data) return <p>Incident {key} was not found.</p>;
  return <Detail key={q.data.key} />;
}

function Detail() {
  const { key } = useParams<{ key: string }>();
  const me = useMe();
  const ask = useConfirm();
  const router = useRouter();
  const search = useSearchParams();
  const inc = useIncident(key).data!;
  const actions = useIncidentActions(inc);
  const [resolving, setResolving] = React.useState(false);
  const [msg, setMsg] = React.useState("");
  const tab = (TABS.find((t) => t.id === search.get("tab"))?.id ?? "overview") as TabId;
  const setTab = (id: TabId) => router.replace(`/incidents/${key}?tab=${id}`, { scroll: false });
  const canWrite = hasRole(me.roles, "monitor");

  const watching = inc.watcher_ids.includes(me.id);
  const watch = useWatchIncident(key, watching);
  const deletion = useDeleteIncident(key);

  async function go(to: (typeof inc)["status"]) {
    setMsg("");
    if (to === "resolved") return setResolving(true);
    const r = await actions.transition(to);
    if (!r.ok) setMsg(r.message);
  }

  async function remove() {
    if (!(await ask({ title: `Delete ${key}?`, body: "This is permanent. Its timeline, comments and attachments go too, and it disappears from handovers and linked tasks.", action: "Delete incident" }))) return;
    setMsg("");
    const r = await deletion.remove();
    if (!r.response.ok) return setMsg(problemDetail(r.error, "Could not delete the incident."));
    router.push("/incidents");
    deletion.refreshAfterRemove();
  }

  const allowed = (inc.allowed_transitions as (typeof inc)["status"][]).filter((s) => s !== "closed" || hasRole(me.roles, "lead"));
  const again = new URLSearchParams({ pipeline_id: inc.pipeline.id, title: inc.title, severity: inc.severity, error_message: inc.error_message });

  return (
    <>
      <p className="mb-4 text-sm">
        <Link href="/incidents" className="link">Incidents</Link>
      </p>
      <header className="mb-8">
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <span className="font-mono text-lg">{inc.key}</span>
          <StatusPill status={inc.status} />
          <SeverityBadge severity={inc.severity} />
          {inc.recurrence_count > 1 && <span className="text-sm text-muted">Seen {inc.recurrence_count} times</span>}
        </div>
        <h1 className="mb-3 max-w-4xl text-4xl">{inc.title}</h1>
        <p className="mb-4 text-sm text-muted">
          <Link href={`/pipelines/${inc.pipeline.slug}`} className="link">{inc.pipeline.name}</Link>
          {" · "}
          {inc.assignee ? `Assigned to ${inc.assignee.full_name}` : "Unassigned"}
        </p>
        <SlaTimers inc={inc} />
      </header>

      <div className="mb-8 flex flex-wrap items-center gap-3">
        {canWrite &&
          allowed.map((s, i) => (
            <Button key={s} variant={i === 0 ? "primary" : "secondary"} onClick={() => go(s)}>
              {TRANSITION_LABEL[s]}
            </Button>
          ))}
        {canWrite && (
          <Button variant="secondary" asChild>
            <Link href={`/incidents/new?${again}`}>Log again</Link>
          </Button>
        )}
        <Button variant="secondary" onClick={() => watch.mutate()} disabled={watch.isPending}>
          {watching ? "Stop watching" : "Watch incident"}
        </Button>
        {hasRole(me.roles, "admin") && (
          <Button variant="secondary" onClick={() => void remove()}>Delete incident</Button>
        )}
        <p role="status" className="text-sm text-sev1">{msg}</p>
      </div>

      {resolving && (
        <ResolvePanel
          inc={inc}
          onCancel={() => setResolving(false)}
          onSubmit={async (f) => {
            const r = await actions.transition("resolved", f);
            if (r.ok) setResolving(false);
            return r;
          }}
        />
      )}

      <Tabs tabs={[...TABS]} value={tab} onChange={setTab} label="Incident sections" />
      <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} className="pt-8">
        {tab === "overview" && <OverviewTab inc={inc} patch={actions.patch} />}
        {tab === "cause" && <RootCauseTab inc={inc} patch={actions.patch} reuseFix={actions.reuseFix} />}
        {tab === "timeline" && <TimelineTab inc={inc} />}
        {tab === "linked" && <LinkedTab inc={inc} />}
        {tab === "attachments" && <AttachmentsTab inc={inc} />}
      </div>
    </>
  );
}
