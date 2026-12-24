import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { StaticModel, TitleBlock } from '../IsoModel';
import { MODEL, SLIDES, type Slide } from '../data';
import { f1 } from '../model';
import { useDocumentTitle } from '../hooks';

const SW = 960;
const SH = 540;

const SlideBody: React.FC<{ slide: Slide; n: number }> = ({ slide, n }) => (
  <>
    <p className="eyebrow">{slide.eyebrow}</p>
    <h2>
      {slide.h2} <em>{slide.h2Turn}</em>
    </h2>
    {slide.kind === 'model' && (
      <div className="art">
        <StaticModel spec={MODEL} testId="guide-deck-model" />
      </div>
    )}
    {slide.kind === 'steps' && (
      <ol className="big">
        {slide.items.map((it) => (
          <li key={it.big}>
            <b>{it.big}</b>
            {it.label}
          </li>
        ))}
      </ol>
    )}
    {slide.kind === 'nums' && (
      <div className="nums">
        {slide.items.map((it) => (
          <div key={it.label}>
            <b>{it.big}</b>
            <span>{it.label}</span>
            <code>{it.src}</code>
          </div>
        ))}
      </div>
    )}
    {slide.kind === 'ghosts' && (
      <div className="ghosts">
        {slide.items.map((it) => (
          <div className="g" key={it.label}>
            <b>{it.big}</b>
            <span>{it.label}</span>
            <code>{it.src}</code>
          </div>
        ))}
      </div>
    )}
    <div className="sfoot">
      <span className="mono" style={{ fontSize: 18 }}>
        {String(n + 1).padStart(2, '0')} / {String(SLIDES.length).padStart(2, '0')}
      </span>
      {slide.cap && (
        <p className="cap" style={{ margin: 0, maxWidth: '40ch' }}>
          {slide.cap}
        </p>
      )}
      <TitleBlock dwg={slide.dwg} status="PROPOSED" w={340} />
    </div>
  </>
);

/** Phone-readable text of the current slide (the 16:9 stage is too small to read at 390px). */
const SlideNotes: React.FC<{ slide: Slide; n: number }> = ({ slide, n }) => (
  <section className="dnotes" aria-live="polite" aria-label="Slide text" data-testid="guide-deck-notes">
    <p className="eyebrow">
      Slide {n + 1} of {SLIDES.length} · {slide.eyebrow}
    </p>
    <h2>
      {slide.h2} {slide.h2Turn}
    </h2>
    {slide.items.length > 0 && (
      <ol>
        {slide.items.map((it) => (
          <li key={it.label}>
            {slide.kind === 'steps' ? it.label : `${it.big} · ${it.label}${it.src ? ` · ${it.src}` : ''}`}
          </li>
        ))}
      </ol>
    )}
    {slide.cap && <p className="cap">{slide.cap}</p>}
  </section>
);

export const DeckPage: React.FC = () => {
  useDocumentTitle('Deck · Sightline Vision OS');
  const location = useLocation();
  const navigate = useNavigate();
  const initial = Math.max(0, Math.min(SLIDES.length - 1, (parseInt(location.hash.slice(2), 10) || 1) - 1));
  const [i, setI] = useState(initial);
  const [full, setFull] = useState(false);
  const [rot, setRot] = useState(false);
  const [box, setBox] = useState({ s: 0.5, w: 0, h: SH * 0.5, left: 0 });
  const shellRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  const go = useCallback(
    (k: number) => {
      const next = Math.max(0, Math.min(SLIDES.length - 1, k));
      setI(next);
      navigate({ hash: `s${next + 1}` }, { replace: true });
    },
    [navigate],
  );

  /* follow #sN links and back/forward between slides */
  useEffect(() => {
    const n = parseInt(location.hash.slice(2), 10);
    if (n >= 1 && n <= SLIDES.length) setI(n - 1);
  }, [location.hash]);

  const fit = useCallback(() => {
    const el = boxRef.current;
    if (!el) return;
    const portrait = full && window.innerHeight > window.innerWidth;
    setRot(portrait);
    const W = portrait ? window.innerHeight : full ? window.innerWidth : el.clientWidth;
    const H = portrait ? window.innerWidth - 60 : full ? window.innerHeight - 140 : Math.max(200, window.innerHeight - 64 - 76 - 24);
    const s = Math.min(W / SW, H / SH);
    setBox({ s, w: full ? SW * s : 0, h: SH * s, left: full ? 0 : (el.clientWidth - SW * s) / 2 });
  }, [full]);

  useLayoutEffect(() => {
    fit();
    window.addEventListener('resize', fit);
    return () => window.removeEventListener('resize', fit);
  }, [fit]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName ?? '';
      if (/INPUT|TEXTAREA|SELECT/.test(tag)) return;
      if (e.key === 'ArrowRight' || e.key === 'PageDown') {
        go(i + 1);
        e.preventDefault();
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
        go(i - 1);
        e.preventDefault();
      } else if (e.key === 'Escape' && full) {
        setFull(false);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [go, i, full]);

  useEffect(() => {
    const onFs = () => {
      if (!document.fullscreenElement && full && !rot) setFull(false);
      else fit();
    };
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, [full, rot, fit]);

  const toggleFull = () => {
    if (full) {
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
      setFull(false);
      return;
    }
    const shell = shellRef.current;
    const req = shell?.requestFullscreen ? shell.requestFullscreen() : Promise.reject(new Error('no fullscreen'));
    req.then(
      () => {
        const orientation = screen.orientation as ScreenOrientation & { lock?: (o: string) => Promise<void> };
        if (orientation?.lock) void orientation.lock('landscape').catch(() => undefined);
        setFull(true);
      },
      () => setFull(true),
    );
  };

  const slide = SLIDES[i];

  return (
    <>
      <h1 className="sr">Sightline Vision OS deck</h1>
      <div
        ref={shellRef}
        className={`deck-shell${full ? ' full' : ''}${rot ? ' rot' : ''}`}
        aria-label="Deck. Use the left and right arrow keys."
        role="region"
        data-testid="guide-deck"
      >
        <div className="wrap">
          <div
            className="stage-box"
            ref={boxRef}
            style={{ height: `${f1(box.h)}px`, width: box.w ? `${f1(box.w)}px` : undefined }}
          >
            <div className="stage" style={{ transform: `scale(${box.s})`, left: `${f1(box.left)}px` }} data-testid="guide-deck-stage">
              {SLIDES.map((s, n) => (
                <section
                  key={s.title}
                  className={`slide ${s.dark ? 'dkS' : 'ltS'}${n === i ? ' on' : ''}`}
                  aria-roledescription="slide"
                  aria-label={`${n + 1} of ${SLIDES.length}: ${s.title}`}
                  aria-hidden={n !== i}
                  data-title={s.title}
                >
                  <SlideBody slide={s} n={n} />
                </section>
              ))}
            </div>
          </div>
          <div className="deck-bar">
            <button className="cta" type="button" onClick={() => go(i - 1)} data-testid="guide-deck-prev">
              ← Previous
            </button>
            <div className="dots">
              {SLIDES.map((s, n) => (
                <button
                  key={s.title}
                  className="dot"
                  type="button"
                  aria-label={`Slide ${n + 1}: ${s.title}`}
                  aria-current={n === i}
                  onClick={() => go(n)}
                >
                  {n + 1}
                </button>
              ))}
            </div>
            <span className="deck-count" aria-live="polite" data-testid="guide-deck-count">
              {i + 1} / {SLIDES.length}
            </span>
            <button className="cta" type="button" onClick={() => go(i + 1)} data-testid="guide-deck-next">
              Next →
            </button>
          </div>
          <div className="deck-tools">
            <button className="cta ghost" type="button" aria-pressed={full} onClick={toggleFull} data-testid="guide-deck-full">
              {full ? 'Exit full screen' : 'Full screen'}
            </button>
          </div>
          <SlideNotes slide={slide} n={i} />
          <p className="cap deck-hint">Arrow keys move between slides. Slides stay 16:9 at every width.</p>
        </div>
      </div>
    </>
  );
};
