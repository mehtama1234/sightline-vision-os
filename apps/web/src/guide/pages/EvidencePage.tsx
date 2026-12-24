import React, { useRef, useState } from 'react';
import { EvidenceSwatch, TitleBlock } from '../IsoModel';
import { CLAIMS, CLAIM_KIND_LABEL, CORRECTED, type ClaimKind } from '../data';
import { useDocumentTitle } from '../hooks';

const KINDS: ClaimKind[] = ['code', 'doc', 'run', 'conflict', 'unknown'];

export const EvidencePage: React.FC = () => {
  useDocumentTitle('Evidence · Sightline Vision OS');
  const [sel, setSel] = useState<string | null>(null);
  const insRef = useRef<HTMLElement>(null);

  const counts = KINDS.reduce<Record<ClaimKind, number>>(
    (acc, k) => ({ ...acc, [k]: CLAIMS.filter((c) => c.kind === k).length }),
    { code: 0, doc: 0, run: 0, conflict: 0, unknown: 0 },
  );
  const max = Math.max(1, ...KINDS.map((k) => counts[k]));
  const c = CLAIMS.find((x) => x.id === sel);

  return (
    <section className="sec sec--top">
      <div className="wrap">
        <p className="eyebrow">Sheet 04 · evidence</p>
        <h1 style={{ marginTop: 10, maxWidth: '26ch' }}>
          Every number, with its line.{' '}
          <em>
            {counts.conflict} still {counts.conflict === 1 ? 'disagrees' : 'disagree'} with the code; {CORRECTED.length} corrected.
          </em>
        </h1>
        <p className="lead">
          Pick a row to see the quote. Code constants are solid; numbers that live only in docs are dotted; numbers
          re-run here are dashed.
        </p>
        <div className="grid g2" style={{ marginTop: 28, alignItems: 'start' }}>
          <div className="sheet">
            <p className="eyebrow" style={{ marginBottom: 12 }}>
              Numbers by how we know them · counted from the table
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }} data-testid="guide-evidence-bars">
              {KINDS.map((k) => (
                <div key={k} className={`evrow${k === 'conflict' ? ' f' : ''}`}>
                  <span className="evk">{CLAIM_KIND_LABEL[k]}</span>
                  <span aria-hidden="true">
                    <EvidenceSwatch kind={k} />
                  </span>
                  <span className="evbar" aria-hidden="true">
                    <span className={k} style={{ width: `${(counts[k] / max) * 100}%` }} />
                  </span>
                  <span className="evn num">{counts[k]}</span>
                </div>
              ))}
            </div>
            <div className="figfoot">
              <p className="cap" style={{ maxWidth: '60ch' }}>
                FIG. 3 — Counts are computed from the rows below. Solid: in the code. Dotted: stated in docs. Dashed:
                re-run here. Double: conflict. Rust: conflicts.
              </p>
              <TitleBlock dwg="SL-03 CLAIMS" status="COMPUTED" w={340} />
            </div>
          </div>
          <aside ref={insRef} tabIndex={-1} aria-live="polite" className="notice ghostbox ins" data-testid="guide-inspector">
            {c ? (
              <>
                <p className="eyebrow">
                  {c.id} · {CLAIM_KIND_LABEL[c.kind]}
                </p>
                <p className="insv">{c.value}</p>
                <p style={{ margin: '4px 0 8px' }}>{c.claim}</p>
                <p className="mono" style={{ margin: 0, fontSize: 13 }}>
                  Source: {c.src}
                </p>
                {c.quote && <p className="quote">“{c.quote}”</p>}
                {c.note && <p style={{ margin: '8px 0 0', fontSize: 15 }}>{c.note}</p>}
              </>
            ) : (
              <p style={{ margin: 0 }}>Pick a row to see where the number comes from.</p>
            )}
          </aside>
        </div>
        <div className="tbl-wrap" style={{ marginTop: 28 }}>
          <table data-testid="guide-claims-table">
            <caption className="eyebrow">Every number on these pages, with its source file and line</caption>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Claim</th>
                <th scope="col">Value</th>
                <th scope="col">Source</th>
                <th scope="col">How we know</th>
              </tr>
            </thead>
            <tbody>
              {CLAIMS.map((row) => (
                <tr key={row.id} className={row.id === sel ? 'sel' : undefined}>
                  <td className="mono">{row.id}</td>
                  <td>
                    <button
                      type="button"
                      className="rowbtn"
                      aria-pressed={row.id === sel}
                      data-testid={`guide-claim-${row.id}`}
                      onClick={() => {
                        setSel(row.id);
                        insRef.current?.focus();
                      }}
                    >
                      {row.claim}
                    </button>
                  </td>
                  <td className="n">{row.value}</td>
                  <td className="mono src">{row.src}</td>
                  <td>
                    <span className={`kind k-${row.kind}`}>{CLAIM_KIND_LABEL[row.kind]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <section aria-labelledby="guide-corrected-h" style={{ marginTop: 28 }} data-testid="guide-corrected">
          <h2 id="guide-corrected-h" className="eyebrow">
            Corrected · {CORRECTED.length} doc claims now match the code
          </h2>
          <ul className="corrected">
            {CORRECTED.map((x) => (
              <li key={x.id}>
                <span className="mono">{x.id}</span> {x.was} <strong>Now:</strong> {x.now}{' '}
                <span className="mono src">{x.where}</span>
              </li>
            ))}
          </ul>
        </section>
        <p className="cap" style={{ marginTop: 12 }}>
          Python tests were re-run on 2026-12-12 with Python 3.12 (extras dev, observability). Browser and container tests
          need a private package token.
        </p>
      </div>
    </section>
  );
};
