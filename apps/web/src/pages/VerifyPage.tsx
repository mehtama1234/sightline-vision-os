import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CoordEvidenceCanvas } from '@mehtama1234/signal-vision-ui/vision';
import { streamVerifyQuery } from '../api/client';
import { adaptGroundedClaims } from '../api/adapters';
import type { EvidenceBundle, VerifyGroundedClaim } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';

const VERIFY_DEFAULT_SHA = GOLDEN_ASSETS[2].sha256;

export const VerifyPage: React.FC = () => {
  const { activeClaimId, setActiveClaimId, setTelemetryContext } = useStudioStore();
  const [question, setQuestion] = useState<string>(
    'Verify Q4 operating margin and check footnote guidance claims with swap-test grounding.',
  );
  const [claims, setClaims] = useState<VerifyGroundedClaim[]>([]);
  const [bundle, setBundle] = useState<EvidenceBundle | null>(null);
  const [streaming, setStreaming] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const runStream = useCallback(
    async (queryText: string) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setStreaming(true);
      setErrorMsg(null);
      setClaims([]);
      setBundle(null);

      try {
        await streamVerifyQuery(
          {
            asset_sha256: VERIFY_DEFAULT_SHA,
            question: queryText,
          },
          {
            onClaim: (claim) => {
              if (controller.signal.aborted) return;
              setClaims((prev) => [...prev, claim]);
            },
            onBundle: (nextBundle) => {
              if (controller.signal.aborted) return;
              setBundle(nextBundle);
              setTelemetryContext({
                gateStatus: nextBundle.gate_status,
                bundle: nextBundle,
                assetSha: nextBundle.input_sha256,
              });
            },
          },
          controller.signal,
        );
      } catch (err) {
        if (controller.signal.aborted) {
          return;
        }
        setErrorMsg((err as Error).message);
      } finally {
        if (!controller.signal.aborted) {
          setStreaming(false);
        }
      }
    },
    [setTelemetryContext],
  );

  useEffect(() => {
    void runStream(question);
    return () => {
      abortRef.current?.abort();
    };
    // Run initial SSE verification stream on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const boxes = useMemo(() => adaptGroundedClaims(claims), [claims]);
  const verifiedCount = useMemo(() => claims.filter((c) => c.claims_allowed).length, [claims]);
  const blockedCount = useMemo(() => claims.filter((c) => !c.claims_allowed).length, [claims]);

  return (
    <section className="sl-stage" aria-label="Sightline Verify Workspace" data-testid="verify-page">
      <form
        className="sl-controls-bar"
        onSubmit={(e) => {
          e.preventDefault();
          void runStream(question);
        }}
      >
        <div className="sl-field sl-field--grow">
          <label className="sl-field-label" htmlFor="verify-question-input">
            Coordinate-Grounded Verification Query (POST SSE)
          </label>
          <input
            id="verify-question-input"
            type="text"
            className="sl-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            data-testid="verify-question-input"
          />
        </div>
        <button
          type="submit"
          className="sd-btn sl-btn-active"
          disabled={streaming}
          data-testid="verify-run-btn"
        >
          {streaming ? 'Streaming SSE...' : 'Verify Claims'}
        </button>
      </form>

      {errorMsg && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Verify stream error: {errorMsg}
        </div>
      )}

      <div className="sl-kpi-strip">
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Streamed Claims</span>
          <span className="sl-kpi-val" data-testid="verify-total-claims">
            {claims.length}
          </span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Swap-Test Pass</span>
          <span className="sl-kpi-val">{verifiedCount}</span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Blocked Hallucinations</span>
          <span className="sl-kpi-val">{blockedCount}</span>
        </div>
        <div className="sl-kpi-tile">
          <span className="sl-kpi-name">Bundle Status</span>
          <span className="sl-kpi-val">{bundle ? bundle.gate_status : 'STREAMING'}</span>
        </div>
      </div>

      <CoordEvidenceCanvas
        imageSrc="sightline://verify/q4-operating-margin-sheet.png"
        imageWidth={1280}
        imageHeight={800}
        boxes={boxes}
        activeClaimId={activeClaimId}
        onHoverClaim={(id) => setActiveClaimId(id ?? undefined)}
        onSelectClaim={(id) => setActiveClaimId(id)}
        showCropLoupe
      />

      <div className="sl-gate-card" aria-label="Grounded Claim List">
        <span className="sd-vision-eyebrow">
          Streamed Grounded Claims (Hover or Click to Highlight Coordinates)
        </span>
        <ul className="sl-claim-list" data-testid="verify-claim-list">
          {claims.map((claim) => {
            const isActive = activeClaimId === claim.claim_id;
            return (
              <li key={claim.claim_id}>
                <button
                  type="button"
                  className={`sl-claim-row ${isActive ? 'sl-claim-row--active' : ''}`}
                  onMouseEnter={() => setActiveClaimId(claim.claim_id)}
                  onFocus={() => setActiveClaimId(claim.claim_id)}
                  onClick={() => setActiveClaimId(claim.claim_id)}
                  data-testid={`verify-claim-${claim.claim_id}`}
                >
                  <div className="sl-claim-header">
                    <span className="sl-gate-name">{claim.claim_id}</span>
                    <span
                      className={`sd-pill ${
                        claim.swap_test_pass && claim.claims_allowed
                          ? 'sd-pill--ok'
                          : 'sd-pill--danger'
                      }`}
                    >
                      {claim.swap_test_pass && claim.claims_allowed
                        ? 'SWAP-TEST PASS'
                        : 'BLOCKED: PRIOR HALLUCINATION'}
                    </span>
                  </div>
                  <p className="sl-claim-text">{claim.claim_text}</p>
                  <span className="sl-claim-coords">
                    bbox=[{claim.bbox_norm.map((n) => n.toFixed(2)).join(', ')}] · conf=
                    {(claim.confidence * 100).toFixed(0)}%
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
};
