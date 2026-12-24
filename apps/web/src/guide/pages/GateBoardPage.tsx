import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchHealth, fetchRun, fetchRuns, reconstructSpatial } from '../../api/client';
import type { GateEvaluation, GateStatus, RunDetail, RunSummary } from '../../api/types';
import { GOLDEN_ASSETS } from '../../store/useStudioStore';
import { METRIC_LIMITS } from '../data';
import { useDocumentTitle } from '../hooks';

/** Page size for GET /v1/runs (the endpoint allows 1..200). */
const RUNS_LIMIT = 50;

const shortRun = (id: string) => id.split('-').slice(0, 3).join('-');
const shortSha = (sha: string) => `${sha.slice(0, 12)}…`;

const GatePill: React.FC<{ status: GateStatus }> = ({ status }) => (
  <span className={`gate ${status === 'PASS' ? 'gate--pass' : 'gate--hold'}`}>{status}</span>
);

/** A value with no endpoint behind it: hatched, dashed, "—", and a tag naming the missing source. */
export const Ghost: React.FC<{ source: string; testId?: string }> = ({ source, testId }) => (
  <span className="ghosttag" data-testid={testId ?? 'guide-ghost'}>
    <b>—</b>
    <span>{source}</span>
  </span>
);

const SkeletonRows: React.FC<{ noun: string; rows?: number }> = ({ noun, rows = 5 }) => (
  <div data-testid="guide-board-loading">
    <p className="sr">Loading {noun}…</p>
    <div className="skel-rows" aria-hidden="true">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skel-row">
          <span />
          <span />
          <span />
        </div>
      ))}
    </div>
    <p className="cap" style={{ marginTop: 12 }}>
      Loading — ghost rows stand in until the list arrives.
    </p>
  </div>
);

const ErrorBox: React.FC<{ message: string; detail: string; onRetry: () => void; testId: string }> = ({
  message,
  detail,
  onRetry,
  testId,
}) => (
  <div className="notice errbox" role="alert" data-testid={testId}>
    <div>
      <p className="eyebrow">Error</p>
      <p>{message}</p>
      <p className="mono" style={{ fontSize: 13 }}>
        {detail}
      </p>
    </div>
    <button className="cta" type="button" onClick={onRetry} data-testid={`${testId}-retry`}>
      Retry
    </button>
  </div>
);

interface CheckRow {
  key: string;
  label: string;
  value: number;
  limit: { cmp: '≤' | '≥'; value: number; from: string } | null;
  limitSrc: string | null;
  verdict: 'within' | 'over' | null;
  gate: GateEvaluation | undefined;
}

/** Build the check rows for one run from its stored Evidence Bundle and gate evaluations. */
function buildChecks(run: RunDetail): CheckRow[] {
  const metrics = (run.evidence_bundle.metrics ?? (run.response.metrics as Record<string, unknown> | undefined) ?? {}) as Record<
    string,
    unknown
  >;
  const evaluations = (Array.isArray(run.response.gate_evaluations) ? run.response.gate_evaluations : []) as GateEvaluation[];
  return Object.entries(metrics)
    .filter((e): e is [string, number] => typeof e[1] === 'number')
    .map(([key, value]) => {
      const spec = METRIC_LIMITS[key];
      const gate = evaluations.find((g) => g.details && key in g.details);
      let limit: CheckRow['limit'] = null;
      if (spec?.detailKey) {
        const ev = evaluations.find((g) => g.details && typeof g.details[spec.detailKey as string] === 'number');
        if (ev) limit = { cmp: spec.cmp, value: ev.details[spec.detailKey as string] as number, from: `gate ${ev.invariant_id} details.${spec.detailKey}` };
      }
      const verdict = limit ? ((limit.cmp === '≤' ? value <= limit.value : value >= limit.value) ? 'within' : 'over') : null;
      return { key, label: spec?.label ?? key.replace(/_/g, ' '), value, limit, limitSrc: spec?.src ?? null, verdict, gate };
    });
}

const RunDetailPanel: React.FC<{ runId: string }> = ({ runId }) => {
  const q = useQuery({ queryKey: ['guide', 'run', runId], queryFn: () => fetchRun(runId) });
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, [runId]);

  let body: React.ReactNode;
  if (q.isPending || (q.isError && q.isFetching)) {
    body = <SkeletonRows noun="run detail" rows={3} />;
  } else if (q.isError) {
    body = (
      <ErrorBox
        message="This run's evidence could not be loaded."
        detail={q.error instanceof Error ? q.error.message : String(q.error)}
        onRetry={() => void q.refetch()}
        testId="guide-detail-error"
      />
    );
  } else {
    const run = q.data;
    const checks = buildChecks(run);
    const evaluations = (Array.isArray(run.response.gate_evaluations) ? run.response.gate_evaluations : []) as GateEvaluation[];
    body = (
      <>
        <dl className="mono" style={{ display: 'grid', gridTemplateColumns: 'max-content minmax(0,1fr)', gap: '4px 12px', fontSize: 13, margin: '8px 0 16px' }}>
          <dt>PRODUCT</dt>
          <dd style={{ margin: 0 }}>{run.product}</dd>
          <dt>GATE</dt>
          <dd style={{ margin: 0 }}>
            <GatePill status={run.gate_status} />
          </dd>
          <dt>REVIEW</dt>
          <dd style={{ margin: 0 }}>
            {run.review_status} · claims allowed: {run.claims_allowed ? 'yes' : 'no'} · reviews recorded: {run.meaning_reviews.length}
          </dd>
          <dt>INPUT SHA-256</dt>
          <dd style={{ margin: 0, wordBreak: 'break-all' }}>{run.input_sha256}</dd>
          <dt>BUNDLE SHA-256</dt>
          <dd style={{ margin: 0, wordBreak: 'break-all' }}>{run.bundle_sha256}</dd>
          <dt>WORKER</dt>
          <dd style={{ margin: 0 }}>{run.worker_mode}</dd>
        </dl>

        {checks.length === 0 ? (
          <p className="cap">This run's Evidence Bundle carries no numeric metrics.</p>
        ) : (
          <div className="tbl-wrap">
            <table data-testid="guide-checks-table">
              <caption className="eyebrow">Each check against its limit · GET /v1/runs/{'{run_id}'}</caption>
              <thead>
                <tr>
                  <th scope="col">Check</th>
                  <th scope="col">Value (run)</th>
                  <th scope="col">Limit</th>
                  <th scope="col">vs limit</th>
                  <th scope="col">Gate</th>
                </tr>
              </thead>
              <tbody>
                {checks.map((c) => (
                  <tr key={c.key}>
                    <td>
                      {c.label}
                      <div className="mono" style={{ fontSize: 13, color: 'var(--guide-muted)' }}>
                        {c.key}
                      </div>
                    </td>
                    <td className="n">{c.value}</td>
                    <td className="mono">
                      {c.limit ? (
                        <>
                          {c.limit.cmp} {c.limit.value}
                          <div style={{ fontSize: 13, color: 'var(--guide-muted)' }}>{c.limit.from}</div>
                        </>
                      ) : c.limitSrc ? (
                        <Ghost source={`no endpoint serves this limit · ${c.limitSrc}`} testId="guide-ghost-limit" />
                      ) : (
                        <span style={{ fontSize: 13, color: 'var(--guide-muted)' }}>no limit mapped</span>
                      )}
                    </td>
                    <td>
                      {c.verdict ? (
                        <span className={`gate ${c.verdict === 'within' ? 'gate--pass' : 'gate--hold'}`}>{c.verdict}</span>
                      ) : c.limitSrc ? (
                        <Ghost source="needs the limit" testId="guide-ghost-vs" />
                      ) : (
                        <span style={{ fontSize: 13, color: 'var(--guide-muted)' }}>—</span>
                      )}
                    </td>
                    <td>{c.gate ? <GatePill status={c.gate.gate_status} /> : <span className="cap">not read by a gate</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {evaluations.length > 0 && (
          <>
            <p className="eyebrow" style={{ margin: '16px 0 8px' }}>
              Gate evaluations stored with this run
            </p>
            <ul style={{ margin: 0, paddingLeft: 20, fontSize: 15 }} data-testid="guide-gate-evaluations">
              {evaluations.map((g) => (
                <li key={`${g.invariant_id}-${g.name}`} style={{ marginBottom: 6 }}>
                  <span className="mono" style={{ fontSize: 13 }}>
                    Invariant {g.invariant_id} · {g.name}
                  </span>{' '}
                  <GatePill status={g.gate_status} />
                  {g.reasons.length > 0 && (
                    <div className="mono" style={{ fontSize: 13, color: 'var(--guide-muted)' }}>
                      {g.reasons.join('; ')}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </>
    );
  }

  return (
    <aside ref={ref} tabIndex={-1} className="card detail" aria-live="polite" aria-busy={q.isFetching} data-testid="guide-run-detail">
      <p className="eyebrow">Selected run</p>
      <h3>{shortRun(runId)}</h3>
      {body}
    </aside>
  );
};

export const GateBoardPage: React.FC = () => {
  useDocumentTitle('Gate board · Sightline Vision OS');
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [selId, setSelId] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const runsQuery = useQuery({ queryKey: ['guide', 'runs', RUNS_LIMIT], queryFn: () => fetchRuns({ limit: RUNS_LIMIT }) });
  const healthQuery = useQuery({ queryKey: ['health'], queryFn: fetchHealth, staleTime: 30_000 });

  const startRun = useMutation({
    mutationFn: () =>
      reconstructSpatial({ asset_sha256: GOLDEN_ASSETS[0].sha256, view_count: 24, enable_sam2_segments: true }),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ['guide', 'runs'] });
      const runId = (res as { run_id?: string }).run_id ?? res.evidence_bundle.run_id;
      setSelId(runId);
    },
  });

  const runs = useMemo(() => runsQuery.data?.runs ?? [], [runsQuery.data]);
  const term = search.trim().toLowerCase();
  const shown = useMemo(
    () =>
      runs.filter(
        (r: RunSummary) =>
          !term || [r.run_id, r.product, r.gate_status, r.review_status, r.bundle_sha256].join(' ').toLowerCase().includes(term),
      ),
    [runs, term],
  );

  const wasError = useRef(false);
  useEffect(() => {
    if (runsQuery.isError) wasError.current = true;
    if (runsQuery.isSuccess && wasError.current) {
      wasError.current = false;
      headingRef.current?.focus();
    }
  }, [runsQuery.isError, runsQuery.isSuccess]);

  const loading = runsQuery.isPending || (runsQuery.isError && runsQuery.isFetching);
  const notPass = runs.filter((r) => r.gate_status !== 'PASS').length;
  const allowed = runs.filter((r) => r.claims_allowed).length;

  let view: React.ReactNode;
  let state: 'loading' | 'error' | 'empty' | 'nomatch' | 'populated';
  if (loading) {
    state = 'loading';
    view = <SkeletonRows noun="runs" />;
  } else if (runsQuery.isError) {
    state = 'error';
    view = (
      <ErrorBox
        message="The gate board could not load runs from the API."
        detail={runsQuery.error instanceof Error ? runsQuery.error.message : String(runsQuery.error)}
        onRetry={() => void runsQuery.refetch()}
        testId="guide-board-error"
      />
    );
  } else if (runs.length === 0) {
    state = 'empty';
    view = (
      <div className="notice ghostbox" data-testid="guide-board-empty">
        <div>
          <p className="eyebrow">Empty</p>
          <p>No runs yet. Start one to fill the board.</p>
          {startRun.isError && (
            <p className="mono" role="alert" style={{ fontSize: 13 }}>
              The run did not start: {startRun.error instanceof Error ? startRun.error.message : String(startRun.error)}
            </p>
          )}
        </div>
        <div className="row" style={{ marginTop: 0 }}>
          <button className="cta" type="button" onClick={() => startRun.mutate()} disabled={startRun.isPending} data-testid="guide-start-run">
            {startRun.isPending ? 'Starting…' : 'Start a Spatial run'}
          </button>
          <Link className="cta ghost" to="/spatial">
            Open Studio
          </Link>
        </div>
      </div>
    );
  } else if (shown.length === 0) {
    state = 'nomatch';
    view = (
      <div className="notice ghostbox" data-testid="guide-board-nomatch">
        <div>
          <p className="eyebrow">Empty</p>
          <p>No runs match “{search}”.</p>
        </div>
        <button className="cta ghost" type="button" onClick={() => setSearch('')}>
          Clear search
        </button>
      </div>
    );
  } else {
    state = 'populated';
    view = (
      <>
        <p className="mono" style={{ fontSize: 13, margin: '0 0 8px' }} data-testid="guide-board-count">
          {shown.length} of {runs.length} runs loaded · {runsQuery.data?.total ?? runs.length} stored
        </p>
        <div className="tbl-wrap">
          <table data-testid="guide-runs-table">
            <caption className="sr">Runs and their gate status, newest first</caption>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Product</th>
                <th scope="col">Gate</th>
                <th scope="col">Review</th>
                <th scope="col">Bundle SHA-256</th>
                <th scope="col">Created (UTC)</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.run_id} className={r.run_id === selId ? 'sel' : undefined}>
                  <td className="mono">
                    <button
                      type="button"
                      className="rowbtn"
                      aria-pressed={r.run_id === selId}
                      onClick={() => setSelId(r.run_id)}
                      data-testid="guide-run-row"
                    >
                      {shortRun(r.run_id)}
                    </button>
                  </td>
                  <td>{r.product}</td>
                  <td>
                    <GatePill status={r.gate_status} />
                  </td>
                  <td className="mono" style={{ fontSize: 13 }}>
                    {r.review_status === 'draft_awaiting_meaning_review' ? 'draft' : r.review_status}
                    {r.claims_allowed ? ' · claims allowed' : ''}
                  </td>
                  <td className="mono" style={{ fontSize: 13 }} title={r.bundle_sha256}>
                    {shortSha(r.bundle_sha256)}
                  </td>
                  <td className="mono" style={{ fontSize: 13 }}>
                    {r.created_at.replace('T', ' ').slice(0, 19)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {selId && <RunDetailPanel runId={selId} />}
      </>
    );
  }

  return (
    <section className="sec sec--top">
      <div className="wrap">
        <p className="eyebrow">Sheet 05 · the main screen · gate board</p>
        <h1 ref={headingRef} tabIndex={-1} style={{ marginTop: 10, maxWidth: '26ch' }}>
          Each run against its gates. <em>Anything but PASS is held.</em>
        </h1>
        <p className="lead">
          Live from the API: runs from GET /v1/runs, one run&apos;s evidence from GET /v1/runs/{'{run_id}'}, worker mode
          from GET /v1/health. Numbers the API does not serve are drawn as ghosts.
        </p>

        <div className="kpis" style={{ marginTop: 24 }} data-testid="guide-kpis">
          <div className="kpi">
            <span className="eyebrow">Runs stored</span>
            <b data-testid="guide-kpi-total">{runsQuery.isSuccess ? runsQuery.data.total : '—'}</b>
            <span className="src">GET /v1/runs · total</span>
          </div>
          <div className="kpi">
            <span className="eyebrow">Held (not PASS)</span>
            <b>{runsQuery.isSuccess ? notPass : '—'}</b>
            <span className="src">of the {runs.length} loaded · gate_status</span>
          </div>
          <div className="kpi">
            <span className="eyebrow">Claims allowed</span>
            <b>{runsQuery.isSuccess ? allowed : '—'}</b>
            <span className="src">of the {runs.length} loaded · claims_allowed</span>
          </div>
          <div className="kpi">
            <span className="eyebrow">Worker mode</span>
            {healthQuery.isSuccess ? (
              <b data-testid="guide-kpi-worker">{healthQuery.data.worker_mode}</b>
            ) : healthQuery.isError ? (
              <Ghost source="GET /v1/health failed" />
            ) : (
              <b>…</b>
            )}
            <span className="src">GET /v1/health · worker_mode</span>
          </div>
          <div className="kpi">
            <span className="eyebrow">Gate limits</span>
            <Ghost source="no endpoint · packages/core/invariants.py" testId="guide-ghost-limits-kpi" />
            <span className="src">limits are code constants the API does not serve</span>
          </div>
        </div>

        <form className="controls" role="search" onSubmit={(e) => e.preventDefault()}>
          <div className="field">
            <label htmlFor="guide-board-q">Search runs</label>
            <input
              id="guide-board-q"
              type="search"
              autoComplete="off"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              data-testid="guide-board-search"
            />
            <span className="hint">Filters the loaded runs by id, product, gate or review. Nothing is sent.</span>
          </div>
          <button className="cta ghost" type="button" onClick={() => void runsQuery.refetch()} disabled={runsQuery.isFetching}>
            {runsQuery.isFetching ? 'Refreshing…' : 'Refresh'}
          </button>
        </form>

        <div aria-live="polite" aria-busy={loading} data-state={state} data-testid="guide-board">
          {view}
        </div>
        <p className="cap" style={{ marginTop: 16 }}>
          Gate status, review status and metrics come from the run&apos;s stored Evidence Bundle. A limit is shown only when the
          run&apos;s own gate evaluation reports it; otherwise it is a ghost naming the line in packages/core/invariants.py.
          Fixtures are synthetic; no patient or personal data.
        </p>
      </div>
    </section>
  );
};
