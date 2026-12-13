import React, { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button, TextField } from '@mehtama1234/signal-desk-ui';
import { ControlGraphStage } from '@mehtama1234/signal-desk-ui/vision';
import { generateStudio } from '../api/client';
import type { AttentionMode } from '../api/types';
import { GOLDEN_ASSETS, useStudioStore } from '../store/useStudioStore';
import { MmlIntroCard } from '../components/MmlIntroCard';
import { PRODUCT_MML } from '../data/productMml';

const STUDIO_DEFAULT_SHA = GOLDEN_ASSETS[1].sha256;

export const StudioPage: React.FC = () => {
  const { guideLocks, toggleGuideLock, setTelemetryContext } = useStudioStore();
  const [steps, setSteps] = useState<number>(4);
  const [attentionMode, setAttentionMode] = useState<AttentionMode>('attention_surgery_hybrid');
  const [prompt, setPrompt] = useState<string>(
    'Editorial studio product shot with locked hero box and 15deg orbit dolly',
  );

  const studioQuery = useQuery({
    queryKey: ['studio-generate', STUDIO_DEFAULT_SHA, steps, attentionMode, prompt],
    queryFn: () =>
      generateStudio({
        asset_sha256: STUDIO_DEFAULT_SHA,
        prompt,
        steps,
        attention_mode: attentionMode,
      }),
    placeholderData: (prev) => prev,
  });

  const data = studioQuery.data;

  useEffect(() => {
    if (data) {
      setTelemetryContext({
        gateStatus: data.gate_status,
        gateEvaluations: data.gate_evaluations,
        bundle: data.evidence_bundle,
        assetSha: STUDIO_DEFAULT_SHA,
      });
    }
  }, [data, setTelemetryContext]);

  const effectiveGuides = useMemo(() => {
    if (!data) return [];
    return data.guides.map((g) => ({
      ...g,
      locked: guideLocks[g.id] !== undefined ? guideLocks[g.id] : g.locked,
    }));
  }, [data, guideLocks]);

  return (
    <section className="sl-stage" aria-label="Sightline Studio Workspace" data-testid="studio-page">
      <MmlIntroCard {...PRODUCT_MML.studio} />
      <div className="sl-controls-bar">
        <div className="sl-field">
          <span className="sl-field-label">Sampling Steps</span>
          <div className="sl-btn-group">
            <Button
              type="button"
              variant={steps === 4 ? 'primary' : 'secondary'}
              aria-pressed={steps === 4}
              onClick={() => setSteps(4)}
              data-testid="studio-steps-4"
            >
              4-Step Rectified Flow
            </Button>
            <Button
              type="button"
              variant={steps === 50 ? 'primary' : 'secondary'}
              aria-pressed={steps === 50}
              onClick={() => setSteps(50)}
              data-testid="studio-steps-50"
            >
              50-Step Legacy DDPM
            </Button>
          </div>
        </div>

        <div className="sl-field">
          <span className="sl-field-label">Attention Architecture</span>
          <div className="sl-btn-group">
            <Button
              type="button"
              variant={attentionMode === 'attention_surgery_hybrid' ? 'primary' : 'secondary'}
              aria-pressed={attentionMode === 'attention_surgery_hybrid'}
              onClick={() => setAttentionMode('attention_surgery_hybrid')}
              data-testid="studio-attn-hybrid"
            >
              Attention Surgery Hybrid
            </Button>
            <Button
              type="button"
              variant={attentionMode === 'full_quadratic' ? 'primary' : 'secondary'}
              aria-pressed={attentionMode === 'full_quadratic'}
              onClick={() => setAttentionMode('full_quadratic')}
              data-testid="studio-attn-quadratic"
            >
              Full Quadratic
            </Button>
          </div>
        </div>

        <div className="sl-field sl-field--grow">
          <TextField
            label="Control Graph Prompt"
            id="studio-prompt-input"
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            data-testid="studio-prompt-input"
          />
        </div>
      </div>

      {studioQuery.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Studio generation error: {(studioQuery.error as Error).message}
        </div>
      )}

      {data && (
        <>
          <div className="sl-kpi-strip">
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Step Reduction</span>
              <span className="sl-kpi-val">{data.step_reduction_x}x</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Inference Latency</span>
              <span className="sl-kpi-val">{data.inference_latency_ms.toFixed(0)} ms</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">Video Compute Cut</span>
              <span className="sl-kpi-val">{data.video_compute_cut_x}x</span>
            </div>
            <div className="sl-kpi-tile">
              <span className="sl-kpi-name">C2PA Provenance</span>
              <span className="sl-kpi-val">{data.c2pa_verified ? 'SIGNED' : 'UNVERIFIED'}</span>
            </div>
          </div>

          <ControlGraphStage
            beforeSrc="sightline://studio/input/hero-product-before.png"
            afterSrc={data.generated_uri}
            stepsUsed={data.steps_used}
            baselineSteps={data.baseline_steps}
            inferenceLatencyMs={data.inference_latency_ms}
            attentionMode={data.attention_mode}
            guides={effectiveGuides}
            c2paSigned={data.c2pa_verified}
            onToggleGuideLock={(guideId) => {
              const target = effectiveGuides.find((g) => g.id === guideId);
              toggleGuideLock(guideId, target ? target.locked : true);
            }}
          />
        </>
      )}
    </section>
  );
};
