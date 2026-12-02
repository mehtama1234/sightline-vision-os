import React, { useMemo, useState } from 'react';

export type FundamentalLimit =
  | 'information'
  | 'waiting_or_movement'
  | 'feedback_or_delay'
  | 'sample_support'
  | 'boundary_constraint'
  | 'incentive_or_proxy_gap';

export interface WhyLadder {
  whatChanged: string;
  whyItHelps: string;
  whyThatMatters: string;
  simplePicture: string;
  disproofTest: string;
}

export interface ProvenanceDrawerProps {
  bundleSha256: string;
  inputAssetSha256: string;
  parentBundleSha256?: string | null;
  c2paVerified: boolean;
  fundamentalLimit: FundamentalLimit;
  cvprSubtheme: string;
  whyLadder: WhyLadder;
  reviewStatus: 'draft_awaiting_meaning_review' | 'approved' | 'rejected';
  claimsAllowed: boolean;
}

export const ProvenanceDrawer: React.FC<ProvenanceDrawerProps> = ({
  bundleSha256,
  inputAssetSha256,
  parentBundleSha256,
  c2paVerified,
  fundamentalLimit,
  cvprSubtheme,
  whyLadder,
  reviewStatus,
  claimsAllowed,
}) => {
  const [copied, setCopied] = useState<boolean>(false);
  const hasParentBundle =
    typeof parentBundleSha256 === 'string' && parentBundleSha256.trim().length > 0;

  const evidenceJson = useMemo(() => {
    return JSON.stringify(
      {
        bundle_sha256: bundleSha256,
        input_asset_sha256: inputAssetSha256,
        ...(hasParentBundle ? { parent_bundle_sha256: parentBundleSha256 } : {}),
        c2pa_verified: c2paVerified,
        fundamental_limit: fundamentalLimit,
        cvpr_subtheme: cvprSubtheme,
        review_status: reviewStatus,
        claims_allowed: claimsAllowed,
        why_ladder: whyLadder,
      },
      null,
      2,
    );
  }, [
    bundleSha256,
    inputAssetSha256,
    hasParentBundle,
    parentBundleSha256,
    c2paVerified,
    fundamentalLimit,
    cvprSubtheme,
    reviewStatus,
    claimsAllowed,
    whyLadder,
  ]);

  const handleCopyJson = async () => {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(evidenceJson);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(true);
    }
  };

  const reviewPillClass =
    reviewStatus === 'approved' && claimsAllowed
      ? 'sd-pill--ok'
      : reviewStatus === 'rejected'
        ? 'sd-pill--danger'
        : 'sd-pill--warn';

  const ladderRungs: Array<{ key: string; label: string; value: string }> = [
    { key: '1', label: '1. What Changed', value: whyLadder.whatChanged },
    { key: '2', label: '2. Why It Helps', value: whyLadder.whyItHelps },
    { key: '3', label: '3. Why That Matters', value: whyLadder.whyThatMatters },
    { key: '4', label: '4. Simple Picture', value: whyLadder.simplePicture },
    { key: '5', label: '5. Disproof Test', value: whyLadder.disproofTest },
  ];

  return (
    <aside
      className="sd-vision-card"
      aria-label="ProvenanceDrawer Evidence Bundle and Why-Ladder Inspector"
    >
      <header className="sd-vision-header">
        <div className="sd-vision-title-group">
          <span className="sd-vision-eyebrow">Cross-Platform Provenance & MML Trace</span>
          <h3 className="sd-vision-title">Evidence Bundle Inspector</h3>
        </div>
        <div className="sd-vision-badges">
          <span
            className={`sd-pill ${c2paVerified ? 'sd-pill--ok' : 'sd-pill--danger'}`}
            data-testid="provenance-c2pa-badge"
          >
            {c2paVerified ? 'C2PA VERIFIED' : 'C2PA UNVERIFIED'}
          </span>
          <span
            className={`sd-pill ${reviewPillClass}`}
            data-testid="provenance-review-pill"
          >
            {reviewStatus} · claims_allowed={String(claimsAllowed)}
          </span>
        </div>
      </header>

      <div className="sd-vision-badges">
        <span className="sd-pill sd-pill--accent" data-testid="provenance-limit-badge">
          Limit: {fundamentalLimit}
        </span>
        <span className="sd-pill" data-testid="provenance-subtheme-badge">
          CVPR 2026: {cvprSubtheme}
        </span>
      </div>

      <div className="sd-provenance-section">
        <span className="sd-vision-eyebrow">SHA-256 Cryptographic Chain</span>
        <div className="sd-hash-row">
          <span className="sd-kpi-label">Input Asset SHA-256</span>
          <code className="sd-hash-value" data-testid="provenance-input-sha">
            {inputAssetSha256}
          </code>
        </div>
        <div className="sd-hash-row">
          <span className="sd-kpi-label">Evidence Bundle SHA-256</span>
          <code className="sd-hash-value" data-testid="provenance-bundle-sha">
            {bundleSha256}
          </code>
        </div>
        {hasParentBundle ? (
          <div className="sd-hash-row">
            <span className="sd-kpi-label">Parent Bundle SHA-256</span>
            <code className="sd-hash-value" data-testid="provenance-parent-bundle-sha">
              {parentBundleSha256}
            </code>
          </div>
        ) : null}
      </div>

      <div className="sd-provenance-section">
        <span className="sd-vision-eyebrow">5-Rung Why-Ladder (First Principles)</span>
        <ol className="sd-ladder-list" data-testid="provenance-why-ladder">
          {ladderRungs.map((rung) => (
            <li key={rung.key} className="sd-ladder-item">
              <span className="sd-ladder-rung">{rung.label}</span>
              <p className="sd-ladder-text">{rung.value}</p>
            </li>
          ))}
        </ol>
      </div>

      <div className="sd-provenance-section">
        <div className="sd-coord-toolbar">
          <span className="sd-vision-eyebrow">Evidence Bundle JSON</span>
          <button
            type="button"
            className="sd-btn"
            onClick={handleCopyJson}
            data-testid="provenance-copy-btn"
          >
            {copied ? 'Copied JSON' : 'Copy JSON'}
          </button>
        </div>
        <pre className="sd-json-preview" data-testid="provenance-json-preview">
          {evidenceJson}
        </pre>
      </div>
    </aside>
  );
};
