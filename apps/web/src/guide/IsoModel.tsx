import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  buildModel,
  cropViewBox,
  desktopScale,
  f1,
  PAINT,
  type BBox,
  type ModelSpec,
  type Prim,
  type Scene,
} from './model';

const FAMILY = { mono: 'var(--guide-mono)', sans: 'var(--guide-sans)' } as const;

export function useReducedMotion(): boolean {
  const query = '(prefers-reduced-motion: reduce)';
  const [reduced, setReduced] = useState(
    () => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(query).matches,
  );
  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const mq = window.matchMedia(query);
    const on = () => setReduced(mq.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);
  return reduced;
}

export function useElementWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    setWidth(el.clientWidth);
    if (typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

function PrimEl({ prim, idPrefix }: { prim: Prim; idPrefix: string }) {
  if (prim.kind === 'text') {
    return (
      <text
        x={prim.x}
        y={prim.y}
        fontSize={prim.fs}
        fontWeight={prim.fw}
        textAnchor={prim.anchor}
        style={{ fill: prim.fill, fontFamily: FAMILY[prim.family], fontVariantNumeric: 'tabular-nums lining-nums' }}
      >
        {prim.text}
      </text>
    );
  }
  return (
    <path
      d={prim.d}
      strokeWidth={prim.sw ?? 0}
      strokeDasharray={prim.dash}
      clipPath={prim.clip ? `url(#${idPrefix}${prim.clip})` : undefined}
      opacity={prim.op}
      strokeLinejoin="round"
      strokeLinecap="round"
      style={{ fill: prim.fill ?? 'none', stroke: prim.stroke ?? 'none' }}
    />
  );
}

interface SceneSvgProps {
  scene: Scene;
  label: string;
  width: number;
  height: number;
  viewBox?: BBox;
  className?: string;
  testId?: string;
}

/** Renders a built scene. `data-cross` exposes the leader/face crossing count (must be 0). */
export const SceneSvg: React.FC<SceneSvgProps> = ({ scene, label, width, height, viewBox, className, testId }) => {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const vb = viewBox ?? scene.vb;
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className={`model ${className ?? ''}`}
      viewBox={vb.map(f1).join(' ')}
      width={f1(width)}
      height={f1(height)}
      role="img"
      aria-label={label}
      data-cross={scene.crossings}
      data-testid={testId}
    >
      {scene.clips.length > 0 && (
        <defs>
          {scene.clips.map((c) => (
            <clipPath key={c.id} id={`${uid}${c.id}`}>
              <path d={c.d} />
            </clipPath>
          ))}
        </defs>
      )}
      {scene.base.map((prim, i) => (
        <PrimEl key={`b${i}`} prim={prim} idPrefix={uid} />
      ))}
      {scene.parts.map((g) => (
        <g key={g.id} className={`part${g.focus ? ' focus' : ''}`} data-part={g.id}>
          {g.prims.map((prim, i) => (
            <PrimEl key={i} prim={prim} idPrefix={uid} />
          ))}
        </g>
      ))}
      <g className="leaders">
        {scene.leaders.map((prim, i) => (
          <PrimEl key={i} prim={prim} idPrefix={uid} />
        ))}
      </g>
      {scene.labels.map((l) => (
        <g key={l.id} className={`lbl${l.focus ? ' f' : ''}`}>
          {l.prims.map((prim, i) => (
            <PrimEl key={i} prim={prim} idPrefix={uid} />
          ))}
        </g>
      ))}
    </svg>
  );
};

/** Static model (no labels by default), used on deck slides. */
export const StaticModel: React.FC<{ spec: ModelSpec; t?: number; labels?: boolean; testId?: string }> = ({
  spec,
  t = 0,
  labels = false,
  testId,
}) => {
  const scene = useMemo(() => buildModel(spec, { t, labels }), [spec, t, labels]);
  return <SceneSvg scene={scene} label={spec.alt} width={scene.W} height={scene.H} testId={testId} />;
};

interface IsoFigureProps {
  spec: ModelSpec;
  /** target explode factor; animates toward it unless reduced motion is on */
  exploded: boolean;
  focus?: string;
  /** max drawing height in px for the desktop figure */
  maxH?: number;
  mobileCaption: string;
  children?: React.ReactNode;
  testId?: string;
}

/**
 * Desktop: the whole labelled model, scaled to fit but never below 13px labels.
 * Phone (<700px): unlabelled overview plus a 2x detail crop of the focus part.
 */
export const IsoFigure: React.FC<IsoFigureProps> = ({ spec, exploded, focus, maxH = 640, mobileCaption, children, testId }) => {
  const reduced = useReducedMotion();
  const target = exploded ? 1 : 0;
  const [t, setT] = useState(target);
  const tRef = useRef(t);
  tRef.current = t;

  useEffect(() => {
    if (reduced || tRef.current === target) {
      setT(target);
      return undefined;
    }
    const from = tRef.current;
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / 600);
      const e = 1 - (1 - k) ** 3;
      setT(from + (target - from) * e);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, reduced]);

  const [deskRef, deskW] = useElementWidth<HTMLDivElement>();
  const [mobRef, mobW] = useElementWidth<HTMLDivElement>();

  const focusId = focus ?? spec.focus;
  const scene = useMemo(() => buildModel(spec, { t, focus: focusId }), [spec, t, focusId]);
  const extent = useMemo(() => {
    const a = buildModel(spec, { t: 0, focus: focusId });
    const b = buildModel(spec, { t: 1, focus: focusId });
    return { W: Math.max(a.W, b.W), H: Math.max(a.H, b.H) };
  }, [spec, focusId]);
  const k = deskW ? desktopScale(deskW, extent.W, maxH, extent.H) : 1;

  const overview = useMemo(() => buildModel(spec, { t, focus: focusId, labels: false }), [spec, t, focusId]);
  const mw = mobW || 326;
  const ovScale = Math.min(1, mw / overview.W);
  const detail = useMemo(() => buildModel(spec, { t, focus: focusId, only: focusId }), [spec, t, focusId]);
  const crop = cropViewBox(detail, ovScale, mw - 4);

  return (
    <div data-testid={testId} data-cross={scene.crossings + detail.crossings}>
      <div className="fig-desk" ref={deskRef}>
        <SceneSvg scene={scene} label={spec.alt} width={scene.W * k} height={scene.H * k} testId="guide-model-desktop" />
      </div>
      <div className="fig-mob" ref={mobRef}>
        <div className="ov">
          <SceneSvg scene={overview} label={spec.alt} width={overview.W} height={overview.H} className="overview" />
        </div>
        <p className="cap" style={{ marginTop: 8 }}>
          {mobileCaption}
        </p>
        <div className="dt">
          <SceneSvg
            scene={detail}
            viewBox={crop.vb}
            width={crop.w}
            height={crop.h}
            label={`Detail A at 2:1: ${spec.focusName}`}
            className="crop"
            testId="guide-model-crop"
          />
        </div>
      </div>
      {children}
    </div>
  );
};

/** Drawing title block. Drawn at 1.1x so the 12-unit cell names render at 13px or more. */
export const TitleBlock: React.FC<{ dwg: string; status?: string; rev?: string; scale?: string; w?: number }> = ({
  dwg,
  status = 'DRAFT',
  rev = 'A',
  scale = 'NTS',
  w: wantW = 380,
}) => {
  const [ref, avail] = useElementWidth<HTMLDivElement>();
  const w = Math.max(280, Math.min(wantW, (avail || 400) / 1.1));
  const cells: Array<[string, string]> = [
    ['DWG', dwg],
    ['REV', rev],
    ['SCALE', scale],
    ['STATUS', status],
  ];
  const cw = [0.34, 0.14, 0.2, 0.32];
  let xx = 0;
  const xs = cells.map((_, i) => {
    const x = xx;
    xx += cw[i] * w;
    return x;
  });
  const label = `Title block ${cells.map((c) => `${c[0]} ${c[1]}`).join(', ')}`;
  return (
    <div className="tb" ref={ref}>
      <svg viewBox={`0 0 ${f1(w)} 46`} width={f1(w * 1.1)} height={f1(46 * 1.1)} role="img" aria-label={label}>
        <path d={`M0.75 0.75h${w - 1.5}v44.5h${-(w - 1.5)}Z`} strokeWidth={1.5} style={{ fill: PAINT.paper, stroke: PAINT.ink }} />
        <path d={xs.slice(1).map((x) => `M${f1(x)} 0.75V45.25`).join('')} strokeWidth={1} style={{ fill: 'none', stroke: PAINT.ink }} />
        {cells.map((c, i) => (
          <React.Fragment key={c[0]}>
            <text x={f1(xs[i] + 8)} y={16} fontSize={12} letterSpacing={0.8} style={{ fill: PAINT.muted, fontFamily: FAMILY.mono }}>
              {c[0]}
            </text>
            <text x={f1(xs[i] + 8)} y={36} fontSize={13} fontWeight={500} style={{ fill: PAINT.ink, fontFamily: FAMILY.mono }}>
              {c[1]}
            </text>
          </React.Fragment>
        ))}
      </svg>
    </div>
  );
};

/** Line-style swatch for how a number is known (solid, dashed, dotted, hatched, double). */
export const EvidenceSwatch: React.FC<{ kind: 'code' | 'doc' | 'run' | 'conflict' | 'unknown' }> = ({ kind }) => {
  const clipId = `guide-ev-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const y = 12;
  let body: React.ReactNode = null;
  if (kind === 'code') body = <path d={`M0 ${y}h64`} strokeWidth={1.5} style={{ stroke: PAINT.ink }} />;
  if (kind === 'run') body = <path d={`M0 ${y}h64`} strokeWidth={1.5} strokeDasharray="6 4" style={{ stroke: PAINT.ink }} />;
  if (kind === 'doc') body = <path d={`M0 ${y}h64`} strokeWidth={1.5} strokeDasharray="1.5 3.5" style={{ stroke: PAINT.ink }} />;
  if (kind === 'conflict') body = <path d={`M0 ${y - 2}h64M0 ${y + 2}h64`} strokeWidth={1} style={{ stroke: PAINT.ink }} />;
  if (kind === 'unknown') {
    let hd = '';
    for (let i = -14; i < 70; i += 8) hd += `M${i} 19L${i + 14} 5`;
    body = (
      <>
        <defs>
          <clipPath id={clipId}>
            <path d="M0 5h64v14h-64Z" />
          </clipPath>
        </defs>
        <path d="M0 5h64v14h-64Z" strokeWidth={1} strokeDasharray="4 3" style={{ fill: 'none', stroke: PAINT.ctl }} />
        <path d={hd} strokeWidth={1} clipPath={`url(#${clipId})`} style={{ stroke: PAINT.ctl }} />
      </>
    );
  }
  return (
    <svg viewBox="0 0 64 24" width={64} height={24} aria-hidden="true" focusable="false">
      {body}
    </svg>
  );
};
