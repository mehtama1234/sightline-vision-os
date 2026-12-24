/**
 * Guide isometric scale-model engine (2.5D, 30 degree projection).
 *
 * Typed port of the approved prototype engine. It produces a plain scene
 * description (paths + texts) that `<IsoModel />` renders as React SVG, so no
 * markup strings are injected. Colours are CSS custom properties defined in
 * `./tokens.css`; this file holds no literal colours.
 *
 * Projection: x = (X - Y) * cos30, y = (X + Y) * sin30 - Z.
 * Leaders exit sideways and then elbow; `crossings` counts sample points of any
 * leader that fall inside a face of another part and must stay 0.
 */

export type Point = [number, number];
export type BBox = [number, number, number, number];

export interface ModelPart {
  id: string;
  x: number;
  y: number;
  z: number;
  a: number;
  b: number;
  h: number;
  kind?: 'ghost' | 'cyl';
  label?: string;
  note?: string;
  source?: string;
  tag?: string;
  /** explode offset along Y at t = 1 */
  dy?: number;
  /** explode lift along Z at t = 1 */
  lift?: number;
  side?: 'left' | 'right';
  tone?: 'esp';
  sx?: number;
  sz?: number;
  tx?: number;
  ty?: number;
  slots?: number;
  lens?: boolean;
  rings?: number;
  open?: boolean;
}

export interface ModelSpec {
  alt: string;
  focus: string;
  focusName: string;
  parts: ModelPart[];
  focusGroup?: string[];
  plate?: { x: number; y: number; a: number; b: number; grid?: number };
}

export interface ModelOptions {
  /** explode factor 0..1 */
  t?: number;
  /** id of the part drawn in rust */
  focus?: string;
  /** draw leaders and labels (default true) */
  labels?: boolean;
  /** only label this part (used for the phone detail crop) */
  only?: string;
}

export interface PathPrim {
  kind: 'path';
  d: string;
  fill?: string;
  stroke?: string;
  sw?: number;
  dash?: string;
  clip?: string;
  op?: number;
}

export interface TextPrim {
  kind: 'text';
  x: number;
  y: number;
  text: string;
  fs: number;
  fw: number;
  fill: string;
  anchor: 'start' | 'middle' | 'end';
  family: 'mono' | 'sans';
}

export type Prim = PathPrim | TextPrim;

export interface PartGroup {
  id: string;
  focus: boolean;
  prims: Prim[];
}

export interface LabelGroup {
  id: string;
  focus: boolean;
  prims: TextPrim[];
}

export interface Scene {
  W: number;
  H: number;
  /** viewBox [x, y, w, h] */
  vb: BBox;
  crossings: number;
  /** box around the focus part, its group and its label (for the 2x crop) */
  fbox: BBox | null;
  clips: Array<{ id: string; d: string }>;
  base: PathPrim[];
  parts: PartGroup[];
  leaders: PathPrim[];
  labels: LabelGroup[];
}

const CO = 0.8660254;

/** Paint references; values live in tokens.css. */
export const PAINT = {
  paper: 'var(--guide-face-top)',
  sand: 'var(--guide-face-left)',
  line: 'var(--guide-face-right)',
  plate: 'var(--guide-plate)',
  ink: 'var(--guide-ink)',
  muted: 'var(--guide-muted)',
  ctl: 'var(--guide-control)',
  esp: 'var(--guide-espresso)',
  peach: 'var(--guide-peach)',
  rust: 'var(--guide-rust)',
  hi: 'var(--guide-hi)',
  tint: 'var(--guide-focus-tint)',
  contact: 'var(--guide-contact)',
  ghostFill: 'var(--guide-ghost-fill)',
  darkTop: 'var(--guide-dark-top)',
  darkLeft: 'var(--guide-dark-left)',
  darkRight: 'var(--guide-dark-right)',
  darkSeam: 'var(--guide-dark-seam)',
} as const;

export const f1 = (v: number): number => Math.round(v * 10) / 10;

const iso = (X: number, Y: number, Z = 0): Point => [(X - Y) * CO, (X + Y) * 0.5 - Z];

const poly = (ps: Point[]): string => `M${ps.map((q) => `${f1(q[0])} ${f1(q[1])}`).join('L')}Z`;

const lerp = (A: Point, B: Point, t: number): Point => [A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t];

export function ellPath(cx: number, cy: number, rx: number, ry: number): string {
  return `M${f1(cx - rx)} ${f1(cy)}a${f1(rx)} ${f1(ry)} 0 1 0 ${f1(2 * rx)} 0a${f1(rx)} ${f1(ry)} 0 1 0 ${f1(-2 * rx)} 0Z`;
}

function ellPts(cx: number, cy: number, rx: number, ry: number, a0: number, a1: number, n: number): Point[] {
  const o: Point[] = [];
  for (let i = 0; i <= n; i += 1) {
    const a = a0 + ((a1 - a0) * i) / n;
    o.push([cx + rx * Math.cos(a), cy + ry * Math.sin(a)]);
  }
  return o;
}

function bboxOf(ps: Point[]): BBox {
  const b: BBox = [1e9, 1e9, -1e9, -1e9];
  for (const q of ps) {
    b[0] = Math.min(b[0], q[0]);
    b[1] = Math.min(b[1], q[1]);
    b[2] = Math.max(b[2], q[0]);
    b[3] = Math.max(b[3], q[1]);
  }
  return b;
}

const union = (a: BBox, b: BBox): BBox => [
  Math.min(a[0], b[0]),
  Math.min(a[1], b[1]),
  Math.max(a[2], b[2]),
  Math.max(a[3], b[3]),
];

/** Even-odd point-in-polygon test. */
export function inPoly(pt: Point, vs: Point[]): boolean {
  const [x, y] = pt;
  let inside = false;
  for (let i = 0, j = vs.length - 1; i < vs.length; j = i, i += 1) {
    const [xi, yi] = vs[i];
    const [xj, yj] = vs[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

interface BoxGeom {
  kind: 'box';
  top: Point[];
  L: Point[];
  R: Point[];
  faces: Point[][];
  anchor: Point;
  side: 'left' | 'right';
  bbox: BBox;
}

interface CylGeom {
  kind: 'cyl';
  c0: Point;
  c1: Point;
  rx: number;
  ry: number;
  faces: Point[][];
  anchor: Point;
  side: 'left' | 'right';
  bbox: BBox;
}

type Geom = BoxGeom | CylGeom;

function geomBox(x: number, y: number, z: number, a: number, b: number, h: number, side: 'left' | 'right'): BoxGeom {
  const top = [iso(x, y, z + h), iso(x + a, y, z + h), iso(x + a, y + b, z + h), iso(x, y + b, z + h)];
  const L = [iso(x, y + b, z + h), iso(x + a, y + b, z + h), iso(x + a, y + b, z), iso(x, y + b, z)];
  const R = [iso(x + a, y, z + h), iso(x + a, y + b, z + h), iso(x + a, y + b, z), iso(x + a, y, z)];
  const anchor = side === 'right' ? iso(x + a, y + b * 0.12, z + h * 0.3) : iso(x + a * 0.12, y + b, z + h * 0.3);
  return { kind: 'box', top, L, R, faces: [L, R, top], anchor, side, bbox: bboxOf([...top, ...L, ...R]) };
}

function geom(pt: ModelPart, z: number): Geom {
  const side = pt.side ?? 'right';
  if (pt.kind === 'cyl') {
    const cx = pt.x + pt.a / 2;
    const cy = pt.y + pt.b / 2;
    const r = Math.min(pt.a, pt.b) / 2;
    const rx = r * 1.2247;
    const ry = r * 0.7071;
    const c0 = iso(cx, cy, z);
    const c1 = iso(cx, cy, z + pt.h);
    const body: Point[] = [
      [c1[0] - rx, c1[1]],
      [c0[0] - rx, c0[1]],
      ...ellPts(c0[0], c0[1], rx, ry, Math.PI, 0, 24).slice(1),
      [c1[0] + rx, c1[1]],
    ];
    const top = ellPts(c1[0], c1[1], rx, ry, 0, Math.PI * 2, 32);
    const ax = side === 'right' ? c0[0] + rx * 0.92 : c0[0] - rx * 0.92;
    return { kind: 'cyl', c0, c1, rx, ry, faces: [body, top], anchor: [ax, (c0[1] + c1[1]) / 2], side, bbox: bboxOf([...body, ...top]) };
  }
  return geomBox(pt.x, pt.y, z, pt.a, pt.b, pt.h, side);
}

const p = (d: string, o: Omit<PathPrim, 'kind' | 'd'> = {}): PathPrim => ({ kind: 'path', d, ...o });

function drawPart(g: Geom, pt: ModelPart, focus: boolean, clipId: string, clips: Scene['clips']): Prim[] {
  const o: Prim[] = [];
  const st = pt.kind === 'ghost' ? PAINT.ctl : focus ? PAINT.rust : PAINT.ink;
  const sw = focus ? 2 : 1.5;

  if (pt.kind === 'ghost' && g.kind === 'box') {
    const hull = [g.top[0], g.top[1], g.R[3], g.R[2], g.L[3], g.L[0]];
    const bb = g.bbox;
    let hd = '';
    clips.push({ id: clipId, d: poly(hull) });
    for (let k = bb[0] - 200; k < bb[2] + 50; k += 9) {
      hd += `M${f1(k)} ${f1(bb[3])}L${f1(k + (bb[3] - bb[1]))} ${f1(bb[1])}`;
    }
    o.push(p(poly(g.L) + poly(g.R) + poly(g.top), { fill: PAINT.ghostFill, stroke: PAINT.ctl, sw: 1.5, dash: '5 4' }));
    o.push(p(hd, { stroke: PAINT.ctl, sw: 1, clip: clipId, op: 0.5 }));
    const c: Point = [(g.top[0][0] + g.top[2][0]) / 2, (g.top[0][1] + g.top[2][1]) / 2];
    o.push({ kind: 'text', x: f1(c[0]), y: f1(c[1] + 6), text: '—', fs: 18, fw: 400, fill: PAINT.muted, anchor: 'middle', family: 'mono' });
    return o;
  }

  if (g.kind === 'cyl') {
    const body = poly(g.faces[0]);
    o.push(p(body, { fill: pt.tone === 'esp' ? PAINT.esp : PAINT.sand, stroke: st, sw }));
    if (pt.rings) {
      let rd = '';
      for (let r = 1; r < pt.rings; r += 1) {
        const yy = g.c1[1] + ((g.c0[1] - g.c1[1]) * r) / pt.rings;
        rd += `M${f1(g.c0[0] - g.rx)} ${f1(yy)}A${f1(g.rx)} ${f1(g.ry)} 0 0 0 ${f1(g.c0[0] + g.rx)} ${f1(yy)}`;
      }
      o.push(p(rd, { stroke: PAINT.ctl, sw: 1 }));
    }
    o.push(p(ellPath(g.c1[0], g.c1[1], g.rx, g.ry), { fill: pt.open ? PAINT.esp : PAINT.paper, stroke: st, sw }));
    if (pt.lens) {
      o.push(p(ellPath(g.c1[0], g.c1[1], g.rx * 0.62, g.ry * 0.62), { fill: PAINT.esp, stroke: st, sw: 1 }));
      o.push(p(ellPath(g.c1[0] - g.rx * 0.18, g.c1[1] - g.ry * 0.2, g.rx * 0.14, g.ry * 0.14), { fill: PAINT.peach }));
    }
    if (focus) o.push(p(body + ellPath(g.c1[0], g.c1[1], g.rx, g.ry), { fill: PAINT.tint }));
    return o;
  }

  const dark = pt.tone === 'esp';
  const tone = dark ? [PAINT.darkTop, PAINT.darkLeft, PAINT.darkRight] : [PAINT.paper, PAINT.sand, PAINT.line];
  o.push(p(poly(g.L), { fill: tone[1], stroke: st, sw }));
  o.push(p(poly(g.R), { fill: tone[2], stroke: st, sw }));
  o.push(p(poly(g.top), { fill: tone[0], stroke: st, sw }));

  let sd = '';
  const seg = (A: Point, B: Point, dy0 = 0, dy1 = 0) => `M${f1(A[0])} ${f1(A[1] + dy0)}L${f1(B[0])} ${f1(B[1] + dy1)}`;
  if (pt.sx) for (let i = 1; i < pt.sx; i += 1) sd += seg(lerp(g.L[0], g.L[1], i / pt.sx), lerp(g.L[3], g.L[2], i / pt.sx), 1, -1);
  if (pt.sz) {
    for (let i = 1; i < pt.sz; i += 1) {
      const t = i / pt.sz;
      const a1 = lerp(g.L[0], g.L[3], t);
      const a2 = lerp(g.L[1], g.L[2], t);
      const a3 = lerp(g.R[0], g.R[3], t);
      sd += `M${f1(a1[0])} ${f1(a1[1])}L${f1(a2[0])} ${f1(a2[1])}L${f1(a3[0])} ${f1(a3[1])}`;
    }
  }
  if (pt.tx) for (let i = 1; i < pt.tx; i += 1) sd += seg(lerp(g.top[0], g.top[1], i / pt.tx), lerp(g.top[3], g.top[2], i / pt.tx));
  if (pt.ty) for (let i = 1; i < pt.ty; i += 1) sd += seg(lerp(g.top[0], g.top[3], i / pt.ty), lerp(g.top[1], g.top[2], i / pt.ty));
  if (sd) o.push(p(sd, { stroke: dark ? PAINT.darkSeam : focus ? PAINT.rust : PAINT.ctl, sw: 1, op: focus && !dark ? 0.6 : 1 }));

  if (pt.slots) {
    let s = '';
    for (let i = 0; i < pt.slots; i += 1) {
      const u = (i + 0.6) / (pt.slots + 0.2);
      const top = lerp(g.R[0], g.R[1], u);
      const bot = lerp(g.R[3], g.R[2], u);
      s += seg(lerp(top, bot, 0.35), lerp(top, bot, 0.65));
    }
    o.push(p(s, { stroke: dark ? PAINT.peach : PAINT.ink, sw: 2 }));
  }
  if (!dark) {
    o.push(p(`M${[g.L[0], g.L[1], g.R[0]].map((q) => `${f1(q[0])} ${f1(q[1] - 1.3)}`).join('L')}`, { stroke: PAINT.hi, sw: 1 }));
  }
  if (focus) o.push(p(poly(g.L) + poly(g.R) + poly(g.top), { fill: PAINT.tint }));
  return o;
}

/** Approximate rendered width of a label line (mono 500 / sans 400 at 14px). */
const labelWidth = (l1: string, l2: string): number => Math.max(l1.length * 8.6, l2.length * 7.6);

/**
 * Build the scene for a model at explode factor `t`.
 * `idPrefix` keeps clip-path ids unique when several models share a page.
 */
export function buildModel(spec: ModelSpec, opt: ModelOptions = {}, idPrefix = 'guide'): Scene {
  const t = opt.t ?? 0;
  const focusId = opt.focus ?? spec.focus;
  const labels = opt.labels !== false;
  const parts = spec.parts.map((pt) => ({ ...pt, y: pt.y + (pt.dy ?? 0) * t, z: pt.z + (pt.lift ?? 0) * t }));
  const G: Record<string, Geom> = {};
  for (const pt of parts) G[pt.id] = geom(pt, pt.z);

  let bb = parts.reduce<BBox>((acc, pt) => union(acc, G[pt.id].bbox), [1e9, 1e9, -1e9, -1e9]);

  let plateGeom: BoxGeom | null = null;
  if (spec.plate) {
    const pl = spec.plate;
    plateGeom = geomBox(pl.x, pl.y, -8, pl.a, pl.b, 8, 'right');
    bb = union(bb, plateGeom.bbox);
  }

  /* leaders: shortest clear exit sideways, then elbow */
  type Lead = { pt: ModelPart; a: Point; ly: number };
  const right: Lead[] = [];
  const left: Lead[] = [];
  for (const pt of parts) {
    if (!pt.label || (opt.only && pt.id !== opt.only)) continue;
    const g = G[pt.id];
    (g.side === 'left' ? left : right).push({ pt, a: g.anchor, ly: 0 });
  }
  const LH = 44;
  const segs: Array<{ id: string; pts: Point[] }> = [];
  const leaders: PathPrim[] = [];
  const labelGroups: LabelGroup[] = [];
  let bb2: BBox = [...bb];
  let fbox: BBox | null = null;

  const lay = (list: Lead[], dir: 1 | -1) => {
    list.sort((m, n) => m.a[1] - n.a[1]);
    let y = -1e9;
    for (const m of list) {
      m.ly = Math.max(m.a[1], y + LH);
      y = m.ly;
    }
    const N = list.length;
    const ob = opt.only && G[opt.only] ? G[opt.only].bbox : bb;
    const base = dir > 0 ? ob[2] + 16 : ob[0] - 16;
    list.forEach((m, k) => {
      const ex = base + dir * 7 * (N - 1 - k);
      const lx = base + dir * 7 * N + dir * 8;
      const focus = m.pt.id === focusId;
      const ghost = m.pt.kind === 'ghost';
      const pts: Point[] = [m.a, [ex, m.a[1]], [ex, m.ly], [lx, m.ly]];
      segs.push({ id: m.pt.id, pts });
      const col = focus ? PAINT.rust : ghost ? PAINT.ctl : PAINT.muted;
      leaders.push(p(`M${pts.map((q) => `${f1(q[0])} ${f1(q[1])}`).join('L')}`, { stroke: col, sw: focus ? 1.75 : 1.25, dash: ghost ? '4 3' : undefined }));
      leaders.push(p(ellPath(m.a[0], m.a[1], 3, 3), { fill: col }));

      const tx = lx + dir * 6;
      const anchor = dir > 0 ? 'start' : 'end';
      const l1 = (m.pt.tag ? `${m.pt.tag}  ` : '') + (m.pt.label ?? '');
      const l2 = ghost ? `— · source: ${m.pt.source ?? 'not in repo'}` : (m.pt.note ?? '');
      const prims: TextPrim[] = [
        { kind: 'text', x: f1(tx), y: f1(m.ly + 5), text: l1, fs: 14, fw: 500, fill: focus ? PAINT.rust : PAINT.ink, anchor, family: 'mono' },
      ];
      if (l2) prims.push({ kind: 'text', x: f1(tx), y: f1(m.ly + 24), text: l2, fs: 14, fw: 400, fill: PAINT.muted, anchor, family: 'sans' });
      labelGroups.push({ id: m.pt.id, focus, prims });

      const w1 = labelWidth(l1, l2);
      const x0 = dir > 0 ? tx : tx - w1;
      const x1 = dir > 0 ? tx + w1 : tx;
      bb2 = union(bb2, [x0, m.ly - 14, x1, m.ly + 30]);
      if (focus) {
        let fb: BBox = [...G[m.pt.id].bbox];
        if (m.pt.id === spec.focus) for (const id of spec.focusGroup ?? []) if (G[id]) fb = union(fb, G[id].bbox);
        fbox = [Math.min(m.a[0], x0, fb[0]), Math.min(m.ly - 16, fb[1]), Math.max(m.a[0], x1, fb[2]), Math.max(m.ly + 32, fb[3])];
      }
    });
  };
  if (labels) {
    lay(right, 1);
    lay(left, -1);
  }

  /* crossing check: no leader sample point may fall inside another part's face */
  let crossings = 0;
  for (const s of segs) {
    for (let i = 0; i < s.pts.length - 1; i += 1) {
      const A = s.pts[i];
      const B = s.pts[i + 1];
      const len = Math.hypot(B[0] - A[0], B[1] - A[1]);
      for (let d = i === 0 ? 4 : 0; d <= len; d += 2) {
        const q: Point = [A[0] + ((B[0] - A[0]) * d) / len, A[1] + ((B[1] - A[1]) * d) / len];
        for (const pt of parts) {
          if (pt.id === s.id && i === 0) continue;
          if (G[pt.id].faces.some((f) => inPoly(q, f))) crossings += 1;
        }
      }
    }
  }

  const pad = 14;
  const W = bb2[2] - bb2[0] + pad * 2;
  const H = bb2[3] - bb2[1] + pad * 2;
  const clips: Scene['clips'] = [];
  const base: PathPrim[] = [];

  if (plateGeom && spec.plate) {
    const pl = spec.plate;
    base.push(p(poly(plateGeom.L), { fill: PAINT.sand, stroke: PAINT.ink, sw: 1 }));
    base.push(p(poly(plateGeom.R), { fill: PAINT.line, stroke: PAINT.ink, sw: 1 }));
    base.push(p(poly(plateGeom.top), { fill: PAINT.plate, stroke: PAINT.ink, sw: 1 }));
    if (pl.grid) {
      let gd = '';
      for (let gx = pl.grid; gx < pl.a; gx += pl.grid) {
        const a1 = iso(pl.x + gx, pl.y, 0);
        const a2 = iso(pl.x + gx, pl.y + pl.b, 0);
        gd += `M${f1(a1[0])} ${f1(a1[1])}L${f1(a2[0])} ${f1(a2[1])}`;
      }
      for (let gy = pl.grid; gy < pl.b; gy += pl.grid) {
        const b1 = iso(pl.x, pl.y + gy, 0);
        const b2 = iso(pl.x + pl.a, pl.y + gy, 0);
        gd += `M${f1(b1[0])} ${f1(b1[1])}L${f1(b2[0])} ${f1(b2[1])}`;
      }
      base.push(p(gd, { stroke: PAINT.line, sw: 1 }));
    }
  }

  const partGroups: PartGroup[] = [];
  parts.forEach((pt, idx) => {
    const g = G[pt.id];
    const prims: Prim[] = [];
    if (pt.z <= 0.01) {
      const cs = iso(pt.x + pt.a / 2, pt.y + pt.b / 2, 0);
      prims.push(p(ellPath(cs[0] + 6, cs[1] + 4, (pt.a + pt.b) * 0.5, (pt.a + pt.b) * 0.2), { fill: PAINT.contact }));
    }
    prims.push(...drawPart(g, pt, pt.id === focusId, `${idPrefix}-h${idx}`, clips));
    partGroups.push({ id: pt.id, focus: pt.id === focusId, prims });
  });

  return {
    W,
    H,
    vb: [bb2[0] - pad, bb2[1] - pad, W, H],
    crossings,
    fbox,
    clips,
    base,
    parts: partGroups,
    leaders,
    labels: labelGroups,
  };
}

/** Smallest rendered label size allowed anywhere (px). Labels are drawn at 14. */
export const MIN_LABEL_PX = 13;
export const LABEL_PX = 14;

/**
 * Display scale for the desktop figure: fit the container, never shrink labels
 * below MIN_LABEL_PX, never blow up beyond 1.5x.
 */
export function desktopScale(containerW: number, maxW: number, maxH: number, sceneH: number): number {
  const fit = Math.min(containerW / maxW, maxH / sceneH, 1.5);
  return Math.max(MIN_LABEL_PX / LABEL_PX, fit);
}

/**
 * Phone detail crop: twice the overview scale around the focus part, capped by
 * the available width but never below the minimum label size.
 */
export function cropViewBox(scene: Scene, overviewScale: number, maxW: number): { vb: BBox; w: number; h: number } {
  const f = scene.fbox ?? [scene.vb[0], scene.vb[1], scene.vb[0] + scene.vb[2], scene.vb[1] + scene.vb[3]];
  const pad = 10;
  const w = f[2] - f[0] + pad * 2;
  const h = f[3] - f[1] + pad * 2;
  const scale = Math.max(MIN_LABEL_PX / LABEL_PX, Math.min(overviewScale * 2, maxW / w));
  return { vb: [f[0] - pad, f[1] - pad, w, h], w: f1(w * scale), h: f1(h * scale) };
}
