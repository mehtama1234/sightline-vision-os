import React, { useState } from 'react';
import { IsoFigure, TitleBlock } from '../IsoModel';
import { MODEL, STEPS } from '../data';
import { useDocumentTitle } from '../hooks';

export const HowPage: React.FC = () => {
  useDocumentTitle('How it works · Sightline Vision OS');
  const [open, setOpen] = useState<number | null>(null);
  const [focusIdx, setFocusIdx] = useState(0);
  const focusStep = STEPS[focusIdx];

  return (
    <section className="sec sec--top">
      <div className="wrap">
        <p className="eyebrow">Sheet 03 · how it works</p>
        <h1 style={{ marginTop: 10, maxWidth: '24ch' }}>
          Six steps from image to receipt. <em>The gate step cannot be skipped.</em>
        </h1>
        <p className="lead">Open a step to see what it does and which file does it. The part it uses turns rust on the model.</p>
        <div className="grid how-grid">
          <ol className="steps" data-testid="guide-steps">
            {STEPS.map((s, i) => {
              const isOpen = open === i;
              const bodyId = `guide-step-body-${i + 1}`;
              return (
                <li key={s.title} className={isOpen ? 'on' : undefined}>
                  <button
                    className="step-btn"
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={bodyId}
                    data-testid={`guide-step-${i + 1}`}
                    onClick={() => {
                      setOpen(isOpen ? null : i);
                      if (!isOpen) setFocusIdx(i);
                    }}
                  >
                    <span className="k">{String(i + 1).padStart(2, '0')}</span>
                    <span>{s.title}</span>
                  </button>
                  <div className="step-body" id={bodyId} hidden={!isOpen}>
                    <p>{s.body}</p>
                    <p className="mono">Code: {s.src}</p>
                    <p className="mono">On the model: {s.partName}</p>
                  </div>
                </li>
              );
            })}
          </ol>
          <figure className="fig fig--flat">
            <IsoFigure
              spec={MODEL}
              exploded
              focus={focusStep.part}
              mobileCaption="DETAIL A · 2:1 — the part for the open step."
              testId="guide-how-model"
            />
            <figcaption className="figfoot">
              <p className="cap">
                FIG. 2 — The model, exploded, with the open step&apos;s part in rust. Rust:{' '}
                <span data-testid="guide-how-part">{focusStep.partName}</span>.
              </p>
              <TitleBlock dwg="SL-02 FLOW" status="MODELLED" />
            </figcaption>
          </figure>
        </div>
      </div>
    </section>
  );
};
