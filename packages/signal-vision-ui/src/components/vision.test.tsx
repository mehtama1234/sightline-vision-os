import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  ControlGraphStage,
  CoordEvidenceCanvas,
  ProvenanceDrawer,
  ReflexTelemetryHUD,
  SensorSpectrumViewer,
  SplatViewport,
} from '../vision';

describe('SplatViewport', () => {
  const baseSegments = [
    {
      id: 'seg-rack-a',
      label: 'Pallet Rack A',
      colorToken: '--sd-accent-1',
      centroid: [1.2, 0.8, 3.4] as [number, number, number],
    },
    {
      id: 'seg-forklift',
      label: 'Forklift Bay 4',
      colorToken: '--sd-accent-2',
      centroid: [-0.9, 0.4, 2.1] as [number, number, number],
    },
  ];

  it('renders METRIC VERIFIED pill, metric ruler, and fires onSelectSegment', () => {
    const onSelect = vi.fn();
    render(
      <SplatViewport
        reprojectionErrorPx={0.94}
        metricScaleVariancePct={1.8}
        segments={baseSegments}
        cameraTrajectory={[
          { t: 0, pos: [0, 1, 4], target: [0, 0, 0] },
          { t: 1.5, pos: [1, 1, 3.5], target: [0, 0, 0] },
        ]}
        onSelectSegment={onSelect}
        showMetricRuler={true}
      />,
    );

    expect(screen.getByTestId('splat-gate-pill')).toHaveTextContent('METRIC VERIFIED');
    expect(screen.getByTestId('splat-metric-ruler')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Forklift Bay 4/i }));
    expect(onSelect).toHaveBeenCalledWith('seg-forklift');
  });

  it('flags CALIBRATION REQUIRED when reprojectionErrorPx > 2.5 or metricScaleVariancePct > 5.0', () => {
    const { rerender } = render(
      <SplatViewport
        reprojectionErrorPx={3.1}
        metricScaleVariancePct={1.2}
        segments={baseSegments}
      />,
    );
    expect(screen.getByTestId('splat-gate-pill')).toHaveTextContent('CALIBRATION REQUIRED');

    rerender(
      <SplatViewport
        reprojectionErrorPx={1.1}
        metricScaleVariancePct={6.4}
        segments={baseSegments}
      />,
    );
    expect(screen.getByTestId('splat-gate-pill')).toHaveTextContent('CALIBRATION REQUIRED');
  });
});

describe('CoordEvidenceCanvas', () => {
  const boxes = [
    {
      claimId: 'clm-01',
      label: 'Q4 operating margin is 24.6%',
      bboxNorm: [0.62, 0.21, 0.78, 0.68] as [number, number, number, number],
      confidence: 0.96,
      swapTestPass: true,
      claimsAllowed: true,
    },
    {
      claimId: 'clm-02',
      label: 'Footnote states 2027 guidance raised 15%',
      bboxNorm: [0.05, 0.85, 0.4, 0.94] as [number, number, number, number],
      confidence: 0.91,
      swapTestPass: false,
      claimsAllowed: false,
    },
  ];

  it('renders swap-test pass vs blocked badges, deterministic SVG fallback, crop loupe, and fires callbacks', () => {
    const onHover = vi.fn();
    const onSelect = vi.fn();

    render(
      <CoordEvidenceCanvas
        imageSrc="s3://sightline-mock/verify/doc.png"
        imageWidth={1280}
        imageHeight={800}
        boxes={boxes}
        onHoverClaim={onHover}
        onSelectClaim={onSelect}
        showCropLoupe={true}
      />,
    );

    expect(screen.getByText(/1 SWAP-TEST PASS/i)).toBeInTheDocument();
    expect(screen.getByText(/1 BLOCKED: PRIOR HALLUCINATION/i)).toBeInTheDocument();

    const boxEl = screen.getByTestId('coord-box-clm-02');
    fireEvent.mouseEnter(boxEl);
    expect(onHover).toHaveBeenCalledWith('clm-02');
    expect(screen.getByTestId('coord-crop-loupe')).toHaveTextContent('clm-02');
    expect(screen.getByTestId('coord-crop-loupe')).toHaveTextContent(
      'BLOCKED: PRIOR HALLUCINATION',
    );

    fireEvent.click(boxEl);
    expect(onSelect).toHaveBeenCalledWith('clm-02');
  });

  it('supports optional Shield labels across header, badges, crop loupe, and claim rows', () => {
    render(
      <CoordEvidenceCanvas
        imageSrc="s3://sightline-mock/shield/doc.png"
        imageWidth={1024}
        imageHeight={768}
        boxes={boxes}
        eyebrow="Sightline Shield · Invariant-7 Adversarial Firewall"
        title="Quarantine Evidence Canvas"
        passLabel="CLEAN REGION"
        blockedLabel="BLOCKED: INJECTION DETECTED"
      />,
    );

    expect(
      screen.getByText('Sightline Shield · Invariant-7 Adversarial Firewall'),
    ).toBeInTheDocument();
    expect(screen.getByText('Quarantine Evidence Canvas')).toBeInTheDocument();
    expect(screen.getByText('1 CLEAN REGION')).toBeInTheDocument();
    expect(screen.getByText('1 BLOCKED: INJECTION DETECTED')).toBeInTheDocument();

    const listItems = screen.getAllByRole('listitem');
    expect(listItems[0]).toHaveTextContent('CLEAN REGION');
    expect(listItems[1]).toHaveTextContent('BLOCKED: INJECTION DETECTED');

    fireEvent.mouseEnter(screen.getByTestId('coord-box-clm-01'));
    expect(screen.getByTestId('coord-crop-loupe')).toHaveTextContent('CLEAN REGION');

    fireEvent.mouseEnter(screen.getByTestId('coord-box-clm-02'));
    expect(screen.getByTestId('coord-crop-loupe')).toHaveTextContent(
      'BLOCKED: INJECTION DETECTED',
    );
  });
});

describe('ControlGraphStage', () => {
  const guides = [
    { id: 'g-layout', kind: 'bbox_layout' as const, label: 'Hero Product Box', locked: true },
    { id: 'g-cam', kind: 'camera_path' as const, label: '15deg Orbit Dolly', locked: false },
  ];

  it('renders hybrid attention badge, C2PA signed/unsigned states, speed bar, and toggles guide locks', () => {
    const onToggle = vi.fn();
    const { rerender } = render(
      <ControlGraphStage
        beforeSrc="s3://sightline-mock/studio/before.png"
        afterSrc="s3://sightline-mock/studio/after.png"
        stepsUsed={4}
        baselineSteps={50}
        inferenceLatencyMs={480}
        attentionMode="attention_surgery_hybrid"
        guides={guides}
        c2paSigned={true}
        onToggleGuideLock={onToggle}
      />,
    );

    expect(screen.getByTestId('studio-attention-badge')).toHaveTextContent(
      /Attention Surgery Hybrid/i,
    );
    expect(screen.getByTestId('studio-c2pa-pill')).toHaveTextContent('C2PA SIGNED');
    expect(screen.getByTestId('studio-speed-bar')).toHaveTextContent('12.5× fewer steps');

    fireEvent.click(screen.getByRole('button', { name: /15deg Orbit Dolly/i }));
    expect(onToggle).toHaveBeenCalledWith('g-cam');

    rerender(
      <ControlGraphStage
        beforeSrc="s3://sightline-mock/studio/before.png"
        afterSrc="s3://sightline-mock/studio/after.png"
        stepsUsed={50}
        baselineSteps={50}
        inferenceLatencyMs={4200}
        attentionMode="full_quadratic"
        guides={guides}
        c2paSigned={false}
      />,
    );

    expect(screen.getByTestId('studio-c2pa-pill')).toHaveTextContent(
      'UNSIGNED — EXPORT BLOCKED',
    );
  });
});

describe('ReflexTelemetryHUD', () => {
  it('renders NOMINAL state within budget and triggers manual SAFE_HOLD callback', () => {
    const onTrigger = vi.fn();
    render(
      <ReflexTelemetryHUD
        samples={[
          {
            timestampMs: 0,
            system1LatencyMs: 14.2,
            system2LatencyMs: 118.0,
            trackingErrorMm: 0.8,
            safetyState: 'NOMINAL',
          },
        ]}
        onTriggerSafeHold={onTrigger}
      />,
    );

    expect(screen.getByTestId('reflex-safety-pill')).toHaveTextContent('NOMINAL');
    expect(screen.queryByTestId('reflex-safe-hold-banner')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('reflex-emergency-btn'));
    expect(onTrigger).toHaveBeenCalledTimes(1);
  });

  it('displays non-compensatory SAFE_HOLD banner with reason when System-2 exceeds 200ms', () => {
    render(
      <ReflexTelemetryHUD
        samples={[
          {
            timestampMs: 40,
            system1LatencyMs: 16.4,
            system2LatencyMs: 245.0,
            trackingErrorMm: 1.3,
            safetyState: 'SAFE_HOLD',
            interlockReason: 'system2_latency_exceeded_200ms',
          },
        ]}
      />,
    );

    expect(screen.getByTestId('reflex-safety-pill')).toHaveTextContent('SAFE_HOLD');
    const banner = screen.getByTestId('reflex-safe-hold-banner');
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveTextContent('system2_latency_exceeded_200ms');
  });
});

describe('SensorSpectrumViewer', () => {
  const channels = [
    { id: 'vv', label: 'SAR-VV', active: true },
    { id: 'vh', label: 'SAR-VH', active: false },
  ];

  it('renders passing TTA/quantization state and fires onToggleChannel', () => {
    const onToggle = vi.fn();
    render(
      <SensorSpectrumViewer
        modality="sar_backscatter"
        channels={channels}
        ttaDriftScore={0.34}
        ttaRollbackTriggered={false}
        quantization={{ precision: 'INT4', accuracyDeltaPct: 1.1, latencyMs: 22.4 }}
        onToggleChannel={onToggle}
      />,
    );

    expect(screen.getByTestId('sensor-tta-pill')).toHaveTextContent('TTA DRIFT BOUNDED');
    expect(screen.getByTestId('sensor-quant-pill')).toHaveTextContent('INT4 PASS');

    fireEvent.click(screen.getByRole('button', { name: 'SAR-VH' }));
    expect(onToggle).toHaveBeenCalledWith('vh');
  });

  it('renders rollback alert and blocked quantization pill when thresholds breach', () => {
    render(
      <SensorSpectrumViewer
        modality="event_camera"
        channels={channels}
        ttaDriftScore={0.89}
        ttaRollbackTriggered={true}
        quantization={{ precision: 'FP4', accuracyDeltaPct: 3.4, latencyMs: 18.2 }}
      />,
    );

    expect(screen.getByTestId('sensor-tta-pill')).toHaveTextContent('TTA ROLLBACK TRIGGERED');
    expect(screen.getByTestId('sensor-rollback-alert')).toBeInTheDocument();
    expect(screen.getByTestId('sensor-quant-pill')).toHaveTextContent('FP4 BLOCKED');
  });

  it('supports scientific_microscopy modality and optional Atlas labels', () => {
    const { rerender } = render(
      <SensorSpectrumViewer
        modality="scientific_microscopy"
        channels={[
          { id: 'dapi', label: 'DAPI-405nm', active: true },
          { id: 'gfp', label: 'GFP-488nm', active: true },
        ]}
        ttaDriftScore={0.18}
        ttaRollbackTriggered={false}
        quantization={{ precision: 'FP16', accuracyDeltaPct: 0.4, latencyMs: 14.5 }}
        eyebrowPrefix="Sightline Atlas"
        title="Multi-Band Instrument & Calibration Viewer"
        driftGaugeLabel="Radiometric Calibration Drift Gauge"
        statusPassLabel="CALIBRATION VERIFIED"
        statusBlockedLabel="CALIBRATION REQUIRED"
        rollbackBannerText="INVARIANT-8 CALIBRATION GATE: RECALIBRATION REQUIRED"
      />,
    );

    expect(screen.getByText('Sightline Atlas · Scientific Microscopy')).toBeInTheDocument();
    expect(screen.getByText('Multi-Band Instrument & Calibration Viewer')).toBeInTheDocument();
    expect(screen.getByText('Radiometric Calibration Drift Gauge')).toBeInTheDocument();
    expect(screen.getByTestId('sensor-tta-pill')).toHaveTextContent('CALIBRATION VERIFIED');
    expect(screen.queryByTestId('sensor-rollback-alert')).not.toBeInTheDocument();

    rerender(
      <SensorSpectrumViewer
        modality="scientific_microscopy"
        channels={[
          { id: 'dapi', label: 'DAPI-405nm', active: true },
          { id: 'gfp', label: 'GFP-488nm', active: false },
        ]}
        ttaDriftScore={0.82}
        ttaRollbackTriggered={true}
        quantization={{ precision: 'FP16', accuracyDeltaPct: 0.4, latencyMs: 14.5 }}
        eyebrowPrefix="Sightline Atlas"
        title="Multi-Band Instrument & Calibration Viewer"
        driftGaugeLabel="Radiometric Calibration Drift Gauge"
        statusPassLabel="CALIBRATION VERIFIED"
        statusBlockedLabel="CALIBRATION REQUIRED"
        rollbackBannerText="INVARIANT-8 CALIBRATION GATE: RECALIBRATION REQUIRED"
      />,
    );

    expect(screen.getByTestId('sensor-tta-pill')).toHaveTextContent('CALIBRATION REQUIRED');
    expect(screen.getByTestId('sensor-rollback-alert')).toHaveTextContent(
      'INVARIANT-8 CALIBRATION GATE: RECALIBRATION REQUIRED',
    );
  });
});

describe('ProvenanceDrawer', () => {
  it('displays SHA-256 chain, C2PA badge, review status lock, 5-Rung Why-Ladder, and copyable JSON', () => {
    render(
      <ProvenanceDrawer
        bundleSha256="1730097f2179a94a236865808bccec685dd92147a523c0c2f1e7a83e46285adb"
        inputAssetSha256="45724fb388c0f04928debe373d754b4101762f8fd91dd5916def67188d39e8d2"
        c2paVerified={true}
        fundamentalLimit="information"
        cvprSubtheme="feed-forward-3dgs"
        reviewStatus="draft_awaiting_meaning_review"
        claimsAllowed={false}
        whyLadder={{
          whatChanged: 'Feed-forward transformer predicts 3D Gaussians directly from multi-view pixels.',
          whyItHelps: 'Eliminates per-scene iterative bundle adjustment loops during initial reconstruction.',
          whyThatMatters: 'Removes the information bottleneck of sparse feature matching on textureless surfaces.',
          simplePicture: 'Like glancing around a room and immediately sketching a scaled floor plan.',
          disproofTest: 'Fail if reprojection error exceeds 2.5 px or metric scale variance exceeds 5.0%.',
        }}
      />,
    );

    expect(screen.getByTestId('provenance-c2pa-badge')).toHaveTextContent('C2PA VERIFIED');
    expect(screen.getByTestId('provenance-review-pill')).toHaveTextContent(
      'draft_awaiting_meaning_review · claims_allowed=false',
    );
    expect(screen.getByTestId('provenance-limit-badge')).toHaveTextContent('information');
    expect(screen.getByTestId('provenance-subtheme-badge')).toHaveTextContent(
      'feed-forward-3dgs',
    );
    expect(screen.getByTestId('provenance-why-ladder').querySelectorAll('li')).toHaveLength(5);
    expect(screen.getByTestId('provenance-json-preview')).toHaveTextContent(
      '1730097f2179a94a236865808bccec685dd92147a523c0c2f1e7a83e46285adb',
    );
    expect(screen.queryByTestId('provenance-parent-bundle-sha')).not.toBeInTheDocument();
    expect(screen.getByTestId('provenance-json-preview').textContent).not.toContain(
      'parent_bundle_sha256',
    );
  });

  it('renders Parent Bundle SHA-256 row and includes parent_bundle_sha256 in JSON when parentBundleSha256 is provided', () => {
    const parentSha = '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08';
    const baseProps = {
      bundleSha256: '1730097f2179a94a236865808bccec685dd92147a523c0c2f1e7a83e46285adb',
      inputAssetSha256: '45724fb388c0f04928debe373d754b4101762f8fd91dd5916def67188d39e8d2',
      c2paVerified: true,
      fundamentalLimit: 'information' as const,
      cvprSubtheme: 'adversarial-firewall',
      reviewStatus: 'draft_awaiting_meaning_review' as const,
      claimsAllowed: false,
      whyLadder: {
        whatChanged: 'Chained Shield inspection directly onto the upstream Reflex bundle.',
        whyItHelps: 'Preserves cryptographic lineage between consecutive stage outputs.',
        whyThatMatters: 'Eliminates provenance gaps across multi-stage visual pipelines.',
        simplePicture: 'Like stamping each customs form with the serial number of the previous seal.',
        disproofTest: 'Fail if parent_bundle_sha256 does not match the upstream bundle SHA-256.',
      },
    };

    const { rerender } = render(
      <ProvenanceDrawer {...baseProps} parentBundleSha256={parentSha} />,
    );

    expect(screen.getByText('Parent Bundle SHA-256')).toBeInTheDocument();
    expect(screen.getByTestId('provenance-parent-bundle-sha')).toHaveTextContent(parentSha);
    const jsonPreview = JSON.parse(
      screen.getByTestId('provenance-json-preview').textContent ?? '{}',
    );
    expect(jsonPreview.parent_bundle_sha256).toBe(parentSha);

    rerender(<ProvenanceDrawer {...baseProps} parentBundleSha256={null} />);
    expect(screen.queryByTestId('provenance-parent-bundle-sha')).not.toBeInTheDocument();
    const jsonPreviewWithoutParent = JSON.parse(
      screen.getByTestId('provenance-json-preview').textContent ?? '{}',
    );
    expect(jsonPreviewWithoutParent).not.toHaveProperty('parent_bundle_sha256');
  });
});

describe('Signal Desk UI Cascade & Token Discipline', () => {
  it('declares @layer sd.tokens, sd.components, sd.boards and contains zero hardcoded hex colors in vision.css', () => {
    const visionCss = readFileSync(
      resolve(__dirname, '../styles/vision.css'),
      'utf-8',
    );
    expect(visionCss).toContain('@layer sd.tokens, sd.components, sd.boards;');
    expect(visionCss).toContain('@layer sd.components {');
    expect(visionCss).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
  });

  it('contains zero hardcoded hex colors across all 6 component TSX files', () => {
    const files = [
      'SplatViewport.tsx',
      'CoordEvidenceCanvas.tsx',
      'ControlGraphStage.tsx',
      'ReflexTelemetryHUD.tsx',
      'SensorSpectrumViewer.tsx',
      'ProvenanceDrawer.tsx',
    ];
    for (const file of files) {
      const content = readFileSync(resolve(__dirname, file), 'utf-8');
      expect(content, `${file} must not contain hardcoded hex colors`).not.toMatch(
        /#[0-9a-fA-F]{3,8}\b/,
      );
    }
  });
});
