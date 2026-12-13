import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Button, Select, TextArea, TextField } from '@mehtama1234/signal-desk-ui';
import { CoordEvidenceCanvas } from '@mehtama1234/signal-desk-ui/vision';
import { createMeaningReview, fetchHealth, streamVerifyQuery } from '../api/client';
import { adaptGroundedClaims } from '../api/adapters';
import type {
  EvidenceBundle,
  MeaningReviewDecision,
  MeaningReviewReceipt,
  VerifyGroundedClaim,
} from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { PRODUCT_MML } from '../data/productMml';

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
  const [reviewerToken, setReviewerToken] = useState('');
  const [reviewDecision, setReviewDecision] = useState<MeaningReviewDecision>('approve');
  const [reviewRationale, setReviewRationale] = useState('');
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [reviewReceipt, setReviewReceipt] = useState<MeaningReviewReceipt | null>(null);
  const [reviewAvailable, setReviewAvailable] = useState<boolean | null>(null);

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
    let active = true;
    void fetchHealth()
      .then((health) => {
        if (active) setReviewAvailable(health.meaning_review_available);
      })
      .catch(() => {
        if (active) setReviewAvailable(false);
      });
    void runStream(question);
    return () => {
      active = false;
      abortRef.current?.abort();
    };
    // Run initial SSE verification stream on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const boxes = useMemo(() => adaptGroundedClaims(claims), [claims]);
  const groundedCount = useMemo(() => claims.filter((c) => c.swap_test_pass).length, [claims]);
  const blockedCount = useMemo(() => claims.filter((c) => !c.swap_test_pass).length, [claims]);
  const selectedClaim =
    claims.find((claim) => claim.claim_id === activeClaimId) ??
    claims.find((claim) => claim.swap_test_pass) ??
    claims[0];
  const approvalEligible = Boolean(
    bundle &&
      selectedClaim?.swap_test_pass &&
      bundle.gate_status === 'PASS' &&
      bundle.c2pa_verified &&
      bundle.claims_allowed === false,
  );

  const submitMeaningReview = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (
      !bundle ||
      !selectedClaim ||
      !reviewAvailable ||
      !reviewerToken.trim() ||
      !reviewRationale.trim()
    ) return;
    setReviewing(true);
    setReviewError(null);
    setReviewReceipt(null);
    try {
      const result = await createMeaningReview(
        bundle.run_id,
        {
          bundle_sha256: bundle.bundle_sha256,
          claim_id: selectedClaim.claim_id,
          decision: reviewDecision,
          rationale: reviewRationale.trim(),
        },
        reviewerToken.trim(),
        `meaning-review-${crypto.randomUUID()}`,
      );
      setReviewReceipt(result.review_receipt);
      setReviewerToken('');
    } catch (error) {
      setReviewError((error as Error).message);
    } finally {
      setReviewing(false);
    }
  };

  return (
    <section className="sl-stage" aria-label="Sightline Verify Workspace" data-testid="verify-page">
      <MmlIntroCard {...PRODUCT_MML.verify} />
      <form
        className="sl-controls-bar"
        onSubmit={(e) => {
          e.preventDefault();
          void runStream(question);
        }}
      >
        <div className="sl-field sl-field--grow">
          <TextField
            label="Coordinate-Grounded Verification Query (POST SSE)"
            id="verify-question-input"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            data-testid="verify-question-input"
          />
        </div>
        <Button
          type="submit"
          variant="primary"
          disabled={streaming}
          data-testid="verify-run-btn"
        >
          {streaming ? 'Streaming SSE...' : 'Verify Claims'}
        </Button>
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
          <span className="sl-kpi-name">Grounded Candidates</span>
          <span className="sl-kpi-val">{groundedCount}</span>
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
        passLabel="Meaning-Approved Claims"
        blockedLabel="Draft or Gate-Breached"
        showCropLoupe
      />

      <div className="sl-gate-card" aria-label="Grounded Claim List">
        <div className="sl-status-banner" role="status">
          A passing swap test makes a claim a grounded candidate. Automated claims remain draft-only
          until an authenticated human meaning review.
        </div>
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
                        !claim.swap_test_pass ? 'sd-pill--danger' : ''
                      }`}
                    >
                      {!claim.swap_test_pass
                        ? 'BLOCKED: PRIOR HALLUCINATION'
                        : 'GROUNDED CANDIDATE · REVIEW REQUIRED'}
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

      <section className="sl-gate-card" aria-label="Meaning Review" data-testid="meaning-review-panel">
        <span className="sd-vision-eyebrow">Meaning Review</span>
        <p className="sl-review-note">
          Review the selected claim against its evidence. Approval is available only when the
          coordinate and swap-test gate, provenance, and bundle gate pass. The credential stays in
          this page&apos;s memory and is cleared after a receipt is returned.
        </p>
        <div className="sl-status-banner" data-testid="meaning-review-source-state">
          Source bundle: {bundle?.review_status ?? 'Awaiting Verify'} · Claims allowed:{' '}
          {bundle?.claims_allowed ? 'yes' : 'no'}
          {selectedClaim ? ` · Claim: ${selectedClaim.claim_id}` : ''}
        </div>
        {reviewAvailable === false && (
          <div className="sl-status-banner" role="status" data-testid="meaning-review-unavailable">
            Meaning Review is not configured on this API. The API administrator must configure a
            reviewer credential and identity before decisions can be recorded.
          </div>
        )}
        {reviewAvailable === null && (
          <div className="sl-status-banner" role="status">
            Checking Meaning Review availability…
          </div>
        )}
        <form className="sl-review-form" onSubmit={submitMeaningReview}>
          <TextField
            label="Reviewer Credential"
            id="meaning-review-token"
            type="password"
            autoComplete="current-password"
            value={reviewerToken}
            onChange={(event) => setReviewerToken(event.target.value)}
            hint="Use the credential configured for this reviewer on the API."
            data-testid="meaning-review-token"
          />
          <Select
            label="Decision"
            id="meaning-review-decision"
            options={[
              { value: 'approve', label: 'Approve' },
              { value: 'revise', label: 'Request revision' },
              { value: 'reject', label: 'Reject' },
            ]}
            value={reviewDecision}
            onChange={(event) => setReviewDecision(event.target.value as MeaningReviewDecision)}
            data-testid="meaning-review-decision"
          />
          <TextArea
            label="Rationale"
            id="meaning-review-rationale"
            value={reviewRationale}
            onChange={(event) => setReviewRationale(event.target.value)}
            rows={3}
            maxLength={4000}
            data-testid="meaning-review-rationale"
          />
          <div className="sl-review-form__footer">
            <span className="sl-nav-desc" data-testid="meaning-review-eligibility">
              {reviewAvailable === false
                ? 'No reviewer credential is configured on the API.'
                : reviewAvailable === null
                  ? 'Checking reviewer configuration.'
                  : reviewDecision !== 'approve' || approvalEligible
                ? 'Decision can be recorded for this claim.'
                : 'Approval blocked: a required grounding or upstream safety gate did not pass.'}
            </span>
            <Button
              type="submit"
              variant="primary"
              disabled={
                reviewing ||
                reviewAvailable !== true ||
                !bundle ||
                !selectedClaim ||
                !reviewerToken.trim() ||
                !reviewRationale.trim() ||
                (reviewDecision === 'approve' && !approvalEligible)
              }
              data-testid="meaning-review-submit"
            >
              {reviewing ? 'Recording review...' : 'Record meaning review'}
            </Button>
          </div>
        </form>
        {reviewError && (
          <div className="sl-status-banner sl-status-banner--error" role="alert">
            Review not recorded: {reviewError}
          </div>
        )}
        {reviewReceipt && (
          <div className="sl-status-banner" role="status" data-testid="meaning-review-receipt">
            Receipt {reviewReceipt.review_id} · {reviewReceipt.reviewer_id} ·{' '}
            {reviewReceipt.review_status} · claims allowed: {reviewReceipt.claims_allowed ? 'yes' : 'no'}
            <br />
            Source bundle remains {bundle?.review_status} with claims allowed: no. Receipt SHA-256:{' '}
            {reviewReceipt.receipt_sha256}
          </div>
        )}
      </section>
    </section>
  );
};
