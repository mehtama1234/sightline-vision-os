import React from 'react';
import type { FundamentalLimit } from '@mehtama1234/signal-desk-ui/vision';
import { MmlConceptSvg, type MmlConceptId } from './MmlConceptSvg';
import { useStudioStore } from '../store/useStudioStore';

export interface MmlIntroCardProps {
  id: string;
  eyebrow: string;
  whyQuestion: string;
  plainAnswer: string;
  fundamentalLimit: FundamentalLimit;
  disproofTest: string;
  conceptId: MmlConceptId;
  svgLabel: string;
  pillarId?: string;
  compact?: boolean;
}

export const MmlIntroCard: React.FC<MmlIntroCardProps> = ({
  id,
  eyebrow,
  whyQuestion,
  plainAnswer,
  fundamentalLimit,
  disproofTest,
  conceptId,
  svgLabel,
  pillarId,
  compact = false,
}) => {
  const openResearchPillar = useStudioStore((s) => s.openResearchPillar);

  return (
    <article
      className={compact ? 'sl-mml-card sl-mml-card--compact' : 'sl-mml-card'}
      data-testid={`mml-intro-${id}`}
    >
      <div className="sl-mml-body">
        <div className="sl-mml-meta">
          <span className="sd-vision-eyebrow">{eyebrow}</span>
          <span className="sd-pill sd-pill--accent" data-testid={`mml-limit-${id}`}>
            limit: {fundamentalLimit}
          </span>
        </div>

        {compact ? (
          <h4 className="sl-mml-question">{whyQuestion}</h4>
        ) : (
          <h3 className="sl-mml-question">{whyQuestion}</h3>
        )}

        <p className="sl-mml-answer">{plainAnswer}</p>

        <div className="sl-mml-disproof">
          <span className="sl-mml-disproof-label">Disproof / Failure Boundary:</span>{' '}
          <span>{disproofTest}</span>
        </div>

        {!compact && pillarId && (
          <div className="sl-mml-actions">
            <button
              type="button"
              className="sd-btn"
              onClick={() => openResearchPillar(pillarId)}
              data-testid={`mml-open-pillar-${id}`}
            >
              Read Full 5-Rung Why-Ladder
            </button>
          </div>
        )}
      </div>

      <figure className="sl-mml-figure">
        <MmlConceptSvg conceptId={conceptId} ariaLabel={svgLabel} />
      </figure>
    </article>
  );
};

export default MmlIntroCard;
