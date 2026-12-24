import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { IsoFigure, TitleBlock } from '../IsoModel';
import { ALWAYS, GHOSTS, MODEL } from '../data';
import { useDocumentTitle } from '../hooks';

export const HomePage: React.FC = () => {
  useDocumentTitle('Sightline Vision OS · scale model');
  const [exploded, setExploded] = useState(false);

  return (
    <>
      <section className="dk hero">
        <div className="wrap hero-grid">
          <div>
            <p className="eyebrow">Sheet 01 · the inspection line</p>
            <h1>
              Every image goes through the same gates. <em>A person signs before a claim counts.</em>
            </h1>
            <p className="lead">
              Sightline Vision OS runs camera and image tasks on one line. Inputs are fingerprinted, results are checked
              by hard pass/fail gates, and every run leaves a sealed receipt.
            </p>
            <div className="row">
              <button
                className="toggle"
                type="button"
                aria-pressed={exploded}
                aria-controls="guide-hero-fig"
                onClick={() => setExploded((v) => !v)}
                data-testid="guide-explode-toggle"
              >
                [ view : {exploded ? 'exploded' : 'assembled'} ]
              </button>
              <Link className="cta ghost" to="/guide/how">
                How it works
              </Link>
            </div>
            <p className="sr" aria-live="polite">
              {exploded ? 'Exploded: each layer lifted apart so every part shows.' : 'Assembled.'}
            </p>
          </div>
          <figure className="fig" id="guide-hero-fig">
            <IsoFigure
              spec={MODEL}
              exploded={exploded}
              maxH={560}
              mobileCaption="DETAIL A · 2:1 — the invariant gate arch, the focus part, at twice the overview scale."
              testId="guide-hero-model"
            />
            <figcaption className="figfoot">
              <p className="cap" style={{ maxWidth: '60ch' }}>
                FIG. 1 — The line as the code wires it. Generic; not to scale. Hatched: not built. Rust: the invariant
                gates.
              </p>
              <TitleBlock dwg="SL-01 MODEL" status="MODELLED" />
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="sec">
        <div className="wrap">
          <p className="eyebrow">Sheet 02 · what the repo cannot show yet</p>
          <h2 style={{ margin: '12px 0 28px', maxWidth: '28ch' }}>
            Three parts are not built yet. <em>They are drawn as ghosts, not zeros.</em>
          </h2>
          <div className="grid g3">
            {GHOSTS.map((g) => (
              <article key={g.tag} className="card ghostcard" data-testid={`guide-ghost-${g.tag}`}>
                <p className="eyebrow">Unknown · {g.tag}</p>
                <h3 className="on-hatch">{g.name}</h3>
                <p className="on-hatch">
                  <span className="mono" style={{ fontSize: 20 }}>
                    —
                  </span>{' '}
                  {g.why}
                </p>
                <p className="src on-hatch">ghost tag · needs: {g.needs}</p>
              </article>
            ))}
          </div>
          <p style={{ marginTop: 20 }}>
            <Link to="/guide/evidence">See every number and its source</Link>
          </p>
        </div>
      </section>

      <section className="dk sec">
        <div className="wrap grid g3">
          {ALWAYS.map((a) => (
            <div key={a.eyebrow}>
              <p className="eyebrow">{a.eyebrow}</p>
              <p className="always">
                {a.plain} <em>{a.turn}</em>
              </p>
            </div>
          ))}
        </div>
      </section>
    </>
  );
};
