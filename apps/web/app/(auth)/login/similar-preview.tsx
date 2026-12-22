/* The product, shown at true size: the Similar incidents panel (SRCH-4). Illustration only. */
export function SimilarPreview() {
  return (
    <div aria-hidden="true" inert className="hidden lg:block">
      <div className="rounded-lg border border-line bg-surface p-6">
        <p className="mb-4 text-sm font-medium text-muted">Similar incidents</p>
        <div className="rounded-md border border-line bg-bg p-6">
          <div className="mb-3 flex items-center justify-between">
            <span className="font-mono text-sm">INC-1002</span>
            <span className="rounded-sm bg-ok px-2 py-0.5 text-sm font-medium text-white">Exact match</span>
          </div>
          <p className="font-medium">orders_daily: relation does not exist</p>
          <p className="mt-1 font-mono text-sm text-muted">
            relation &quot;stg.orders_&lt;N&gt;&quot; does not exist (line &lt;N&gt;)
          </p>
          <dl className="mt-4 grid gap-3 text-base">
            <div>
              <dt className="text-sm text-muted">Root cause</dt>
              <dd>Upstream renamed the staging table after a schema change.</dd>
            </div>
            <div>
              <dt className="text-sm text-muted">Fix</dt>
              <dd>Point the extract at the new table, then rerun the load stage.</dd>
            </div>
          </dl>
          <div className="mt-6 flex gap-3">
            <span className="inline-flex h-11 items-center rounded-sm bg-action px-6 font-medium text-action-ink">
              Link as recurrence
            </span>
            <span className="inline-flex h-11 items-center rounded-sm border border-ink px-6 font-medium">
              Open
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
