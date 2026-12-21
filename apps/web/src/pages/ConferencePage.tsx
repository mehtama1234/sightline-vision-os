import React, { useCallback, useEffect, useState } from 'react';

type TabId = 'deck' | 'whitepaper' | 'course' | 'atlas';

const VISION_THEMES: Array<{
  name: string;
  papers: number;
  subthemes: number;
  subtrends: number;
  lab: string;
  code: string;
  stage: string;
  highlight: string;
}> = [
  { name: '3D Shape', papers: 1123, subthemes: 9, subtrends: 34, lab: '30.4%', code: '18.0%', stage: 'Maturing Fast', highlight: 'Live 3D room maps, one-pass 3D dots, two-camera depth.' },
  { name: 'Time & Video', papers: 726, subthemes: 9, subtrends: 36, lab: '36.1%', code: '22.2%', stage: 'In Live Products', highlight: 'Pinned landmark frames, long clips, solid-overlap physics checks.' },
  { name: 'Vision + Words', papers: 628, subthemes: 14, subtrends: 46, lab: '30.8%', code: '30.7%', stage: 'Maturing Fast', highlight: 'Screen-clicking agents (62.5% lab), flipped-photo reading checks.' },
  { name: 'Make Pixels', papers: 586, subthemes: 9, subtrends: 36, lab: '41.0%', code: '25.6%', stage: 'In Live Products', highlight: '4-step image creation, text-guided editing (57.1% lab), locked lighting.' },
  { name: 'Frontier & Trust', papers: 438, subthemes: 8, subtrends: 26, lab: '17.2%', code: '29.7%', stage: 'Blocked by Hard Limits', highlight: 'Attack defense (0.0% lab), camera-chip seals, scientific sensors.' },
  { name: 'Name & Locate', papers: 276, subthemes: 6, subtrends: 23, lab: '12.8%', code: '31.5%', stage: 'In Live Products', highlight: 'Weather & camera shift (3.2% lab), pixel outlining (3.4% lab).' },
  { name: 'Learn & Shrink', papers: 117, subthemes: 5, subtrends: 20, lab: '16.4%', code: '37.6%', stage: 'Maturing Fast', highlight: '4-bit edge memory (4x smaller), locked anchor self-training.' },
  { name: 'Vision That Acts', papers: 65, subthemes: 5, subtrends: 15, lab: '27.8%', code: '27.7%', stage: 'Early Frontier', highlight: 'Robot body control (66.7% lab), 20 ms local motor safety stops.' },
];

interface SlideItem {
  num: string;
  kicker: string;
  title: string;
  emphasis: string;
  thesis: string;
  metrics: Array<[string, string]>;
  visualLabels: [string, string, string, string];
  footnote: string;
  talkTrack: string;
}

const SLIDES: SlideItem[] = [
  {
    num: '01',
    kicker: 'KEYNOTE · VISUAL & PHYSICAL AI 2026',
    title: 'From flat photos to safe 3D action:',
    emphasis: 'six real limits explain all 4,073 papers.',
    thesis:
      'Every lasting gain across 4,073 CVPR 2026 papers removes one of six real limits: missing light, slow waiting, late feedback, thin examples, hardware ceilings, or misleading scores.',
    metrics: [
      ['CVPR Papers', '4,073'],
      ['Topics', '65'],
      ['Graphics Topics', '8'],
      ['Python Checks', '11 / 11'],
    ],
    visualLabels: ['Capture + Seal', 'Live 3D Maps', 'Saved Recipes', '20 ms Stop'],
    footnote: 'Numbers come directly from CVPR 2026, SIGGRAPH 2026, ReCoSplat (2603.09968), and Tool Search (2612.06322).',
    talkTrack:
      'Start with the six hard limits directly. Once you name which physical wall a method removes, four thousand scattered papers become one clear map.',
  },
  {
    num: '02',
    kicker: 'FIRST PRINCIPLES · FIVE DIRECT WHYS',
    title: 'Never accept a higher score alone:',
    emphasis: 'ask why five times until you hit physics.',
    thesis:
      'A single photo divides object size by distance, erasing exact meters. A 400 ms planner lets a moving robot wrist travel 40 cm blind. Naming the physical cause shows what software can fix.',
    metrics: [
      ['Hard Limits', '6'],
      ['Why Steps', '5'],
      ['Course Ideas', '20'],
      ['Disproof Tests', '20'],
    ],
    visualLabels: ['Light & Data', 'Wait & Delay', 'Limits & Score', '5 Whys -> Check'],
    footnote: 'Every claim names the exact physical test that would prove it wrong.',
    talkTrack:
      'A 10 cm box at 1 meter and a 100 cm box at 10 meters hit the exact same pixels. No bigger prompt can invent light rays that never entered the lens.',
  },
  {
    num: '03',
    kicker: 'WHERE BIG LABS CROWD VS OPEN GAPS',
    title: 'Big company labs crowd image creation and robots,',
    emphasis: 'leaving camera shift and security almost empty.',
    thesis:
      'Across 2,371 resolved papers, big labs write 66.7% of robot control and 62.5% of screen-clicking agents. Weather shift (3.2%) and attack defense (0.0%) stay almost empty.',
    metrics: [
      ['Robot Control', '66.7%'],
      ['Screen Agents', '62.5%'],
      ['Camera Shift', '3.2%'],
      ['Attack Defense', '0.0%'],
    ],
    visualLabels: ['Robot 66.7%', 'Screen 62.5%', 'Shift 3.2%', 'Defense 0.0%'],
    footnote: 'Simple rule: reuse open models above 30% lab share; build your own checks below 15%.',
    talkTrack:
      'Point out Earth-watching sensors: only 11.1% company lab share paired with 44.9% public code.',
  },
  {
    num: '04',
    kicker: 'BLOCKED OBJECTS & ONE-PHOTO DISTANCE',
    title: 'Visible parts rescue blocked objects,',
    emphasis: 'yet one frozen photo cannot measure meters.',
    thesis:
      'Matching visible wheels and handles finds a bicycle hidden behind a pole. One-pass 3D models cut room setup from 30 minutes to milliseconds. Exact centimeters still require two camera angles.',
    metrics: [
      ['3D Lab Share', '30.1%'],
      ['Perception Lab', '12.7%'],
      ['One-Photo Depth', '0.96x'],
      ['Two-View Depth', '4.9x'],
    ],
    visualLabels: ['Blocked Rays', 'Part Spacing', 'Two-View Math', '4.9x vs 0.96x'],
    footnote: 'Light limit: two cameras form a triangle for exact depth; one photo gives only a single ray.',
    talkTrack:
      'Two cameras at known spacing form a triangle with the target point so depth is solved directly. One camera gives only one ray.',
  },
  {
    num: '05',
    kicker: 'LIVE 3D MAPS · RECOSPLAT (2603.09968)',
    title: 'Draw your 3D map beside the live camera',
    emphasis: 'and drop 94.44% of old early-layer memory.',
    thesis:
      'ReCoSplat reads 4 to 8 live frames beside a fresh drawing of its 3D map so wall shifts show up right away. Dropping old notes in 10 of 18 early layers holds 600 views under 12 GB.',
    metrics: [
      ['Live Speed', '45.1 / sec'],
      ['At View 256', '41.1 / sec'],
      ['Memory @ 600v', '<12 GB'],
      ['Sharpness Score', '22.10'],
    ],
    visualLabels: ['4-8 Live Views', '94.44% Cut', 'Live 3D Map', '45.1 / sec Loop'],
    footnote: 'Add-only chunks leave a -0.91 sharpness seam on long closed loops; a loop check catches 100%.',
    talkTrack:
      'Early layers only read local edges inside the current chunk, while deep layers track global room positions.',
  },
  {
    num: '06',
    kicker: 'LONG VIDEO & SOLID PHYSICS',
    title: 'Pinned landmark frames cut long-video cost,',
    emphasis: 'and overlap checks catch balls passing through walls.',
    thesis:
      'Comparing every video frame to every past frame grows 16x when clip length grows 4x. Keeping nearby frames plus pinned landmark frames grows linearly. Solid-overlap checks catch collisions pixel scores miss.',
    metrics: [
      ['Video Lab Share', '35.2%'],
      ['Compute Growth', 'Linear'],
      ['Overlap Pixels', '<1%'],
      ['Overlap Limit', '0 mm'],
    ],
    visualLabels: ['Nearby Frames', 'Pinned Landmarks', '0 mm Overlap', 'Linear Cost'],
    footnote: 'Score gap: a ball passing through a wall touches under 1% of pixels, so pixel error barely moves.',
    talkTrack:
      'When a generated cup passes through a table, 99% of room pixels still look sharp, so average pixel loss stays tiny while physics fails.',
  },
  {
    num: '07',
    kicker: 'TESTING WHETHER MODELS ACTUALLY LOOK',
    title: 'Flip the photo under the exact same question',
    emphasis: 'to catch models guessing from text memory.',
    thesis:
      'Language models often answer photo questions from text habits without reading pixels. Pair each question with an edited photo where the answer flips. Screen agents must also verify exact click boxes first.',
    metrics: [
      ['Photo-Text Lab', '29.7%'],
      ['Screen Agents', '62.5%'],
      ['Flipped Rule', 'Both Right'],
      ['Unchecked Click', 'Blocked'],
    ],
    visualLabels: ['Photo A', 'Flipped Photo B', 'Exact Click Box', 'Both Must Flip'],
    footnote: 'Single-photo quizzes reward memorized text habits instead of reading pixels.',
    talkTrack:
      'If a factory valve is closed 94% of the time, guessing closed scores 94%. Pairing an open-valve photo catches blind guessing on the first try.',
  },
  {
    num: '08',
    kicker: 'FAST IMAGE CREATION & LOCKED LIGHT',
    title: 'Straighten the image path to four steps',
    emphasis: 'and lock surface tilt so shadows move cleanly.',
    thesis:
      'Curved noise-to-image paths force 50 tiny steps so edges do not blur. Straightening the path cuts generation to 4 big steps (12.5x fewer). Locking paint and surface tilt keeps 98% of outlines.',
    metrics: [
      ['Image Gen Lab', '40.2%'],
      ['Steps Cut', '50 -> 4'],
      ['Locked Maps', '4 Maps'],
      ['Shape Kept', '98%'],
    ],
    visualLabels: ['4 Straight Steps', 'Paint + Tilt', 'Locked Shape', '12.5x · 98%'],
    footnote: 'Straight paths cut wait time; locked surface tilt stops shadows from shifting edges.',
    talkTrack:
      'Along a curved path, large steps overshoot and blur edges. Along a straight path, 4 big steps land directly on sharp pixels.',
  },
  {
    num: '09',
    kicker: 'ROBOT SAFETY · TWO SEPARATE CLOCKS',
    title: 'Slow planners need 400 milliseconds to think;',
    emphasis: 'a hard 20 ms local loop must guard every motor.',
    thesis:
      'At 1 meter per second, a robot wrist travels 40 cm during one 400 ms planner pass. A separate local loop checks motor force every 20 ms. It cuts an 84-unit overload straight to 0.',
    metrics: [
      ['Planner Wait', '400 ms'],
      ['Motor Stop Loop', '20 ms'],
      ['Force Clamped', '84 -> 0'],
      ['Robot Lab', '66.7%'],
    ],
    visualLabels: ['400 ms Goal', '20 ms Watchdog', '0 Force Stop', 'Hard Motor Clamp'],
    footnote: 'Soft training penalties lower average force yet cannot stop one rare hardware spike.',
    talkTrack:
      'At 1 meter per second, 0.4 seconds equals 40 cm of blind wrist travel. That physical number is why slow planners cannot drive motors directly.',
  },
  {
    num: '10',
    kicker: 'EDGE MEMORY, FOG & CAMERA-CHIP SEALS',
    title: 'Read radar and heat through smoke,',
    emphasis: 'and lock a math fingerprint inside the camera chip.',
    thesis:
      'Locked anchor frames stop live edge self-training from collapsing. Protecting 1% giant channels keeps 4-bit models sharp at 4x less memory. Radar passes through fog, and chip seals catch any 1-byte fake edit.',
    metrics: [
      ['4-Bit Memory Cut', '4.0x'],
      ['Earth Open Code', '44.9%'],
      ['Attack Lab Share', '0.0%'],
      ['1-Byte Catch', '100%'],
    ],
    visualLabels: ['Heat & Radar', '4-Bit + 1% Guard', 'Chip Math Seal', '100% Catch'],
    footnote: 'Attack defense at 0.0% lab share is the widest open safety gap in CVPR 2026.',
    talkTrack:
      'Longer radio waves pass around fog droplets that scatter visible light. Changing even 1 pixel breaks a camera-chip fingerprint with zero retraining.',
  },
  {
    num: '11',
    kicker: 'CHECKED TOOL CODE (ARXIV:2612.06322)',
    title: 'Writing code to combine focused geometry tools',
    emphasis: 'wins 16 of 16 3D math tests over single guesses.',
    thesis:
      'Calling a gravity-vertical tool (reused 99%) and two-camera matcher (reused 100%) inside checked Python code cuts opposite-side building angle error from 65.7° to 2.8°. Motion tracking improves 5.8x.',
    metrics: [
      ['Opus 5.5 Wins', '16 / 16'],
      ['Astra / Argon', '15 / 14'],
      ['Building Angle', '2.8° vs 65.7°'],
      ['Motion Gain', '5.8x'],
    ],
    visualLabels: ['Gravity 99%', 'Two-View 100%', 'Body Track 84%', '16 / 16 Wins'],
    footnote: 'Gravity pulls every wall straight down, aligning two cameras even with zero shared pixels.',
    talkTrack:
      'Two opposite sides of a building share zero pixels yet share gravity. That single physical fact aligns both cameras to 2.8 degrees.',
  },
  {
    num: '12',
    kicker: 'SAVING VERIFIED RECIPES FOR LIVE SPEED',
    title: 'Save proven tool recipes in a 5 ms bank,',
    emphasis: 'cut 94.03% of wait time, and block every dip.',
    thesis:
      'Running full multi-step code search on every live frame is too slow. Saving verified recipes runs repeated scenes in ~5 ms. Only brand-new failures escalate, and a guard blocks every single-photo drop.',
    metrics: [
      ['Wait Time Cut', '94.03%'],
      ['Saved Recipe Hit', '~5 ms'],
      ['Bad-Edit Catch', '100%'],
      ['Verified Tests', '607'],
    ],
    visualLabels: ['Saved ~5 ms', '1-Shot Repair', 'New-Scene Search', '100% Guard'],
    footnote: 'Verified across Sightline Vision OS (361 tests), Lumen Graphics OS (246 tests), and 11 Python labs.',
    talkTrack:
      'Close with the practical result: checked tool accuracy at 5-millisecond live speed, verified across 607 automated tests.',
  },
];

const COURSE_UNITS: Array<{
  num: string;
  question: string;
  mechanism: string;
  limit: string;
  disproof: string;
}> = [
  {
    num: 'Unit 01',
    question: 'Why does a vision detector ace clear photos yet miss hidden or shifted objects?',
    mechanism: 'Matching visible parts rescues blocked objects; weather and camera shift sit at 3.2% big-lab share.',
    limit: 'information · sample_support',
    disproof: 'Hiding 40% of the object drops part-aware recall identically to whole-box matching.',
  },
  {
    num: 'Unit 02',
    question: 'How can a model predict 3D shape in one pass instead of fitting for an hour?',
    mechanism: 'Feed-forward 3D Gaussian splats (30.1% lab) + HAMMER single-view scale wall (0.96x).',
    limit: 'waiting_or_movement · information',
    disproof: 'A monocular model predicts exact centimeter size of randomly scaled smooth spheres in blank space.',
  },
  {
    num: 'Unit 03',
    question: 'Why does a live 3D stream run out of memory, and how does causal render-and-compare fix it?',
    mechanism: 'ReCoSplat 45.1 FPS causal chunks + 10/18 early KV truncation (<12 GiB @ 600 views, 94.44% cut).',
    limit: 'feedback_or_delay · waiting_or_movement',
    disproof: 'Removing rendered map feedback from chunk inputs leaves DL3DV PSNR unchanged at 22.10 dB.',
  },
  {
    num: 'Unit 04',
    question: 'Why do video models forget objects after ten seconds, and how does attention surgery help?',
    mechanism: 'Sparse keyframe anchors O(T) + solid-contact physics gates (35.2% lab share).',
    limit: 'waiting_or_movement · incentive_or_proxy_gap',
    disproof: 'Adding global keyframe anchors produces the exact same color-flip rate after an 8-second pan.',
  },
  {
    num: 'Unit 05',
    question: 'Why can a vision-language model pass a quiz while ignoring the picture?',
    mechanism: 'Counterfactual image swap gates + grounded GUI [x1,y1,x2,y2] clicks (62.5% lab share).',
    limit: 'incentive_or_proxy_gap · information',
    disproof: 'Replacing the photo with a blank gray square drops accuracy to chance while swaps flip 100%.',
  },
  {
    num: 'Unit 06',
    question: 'How do four-step flow models draw sharp scenes without taking fifty tiny hops?',
    mechanism: 'Rectified flow 50->4 steps (40.2% lab) + Lumen explicit albedo/normal/light control passes.',
    limit: 'waiting_or_movement · boundary_constraint',
    disproof: 'Measuring path curvature shows the 4-step model has higher curvature than 50-step diffusion.',
  },
  {
    num: 'Unit 07',
    question: 'Why can a slow thinking model never steer a moving robot arm directly?',
    mechanism: 'Dual-system 2 Hz VLA + 50 Hz SAFE_HOLD reflex + 84->0 Nm HAL torque clamps (66.7% lab).',
    limit: 'feedback_or_delay · boundary_constraint',
    disproof: 'A cloud 400 ms VLA stops a 1 m/s arm within 2 mm of an unexpected hand on 100% of trials.',
  },
  {
    num: 'Unit 08',
    question: 'How can an edge model adapt to a new camera without leaking memory or drifting?',
    mechanism: 'Anchor-replayed online TTA + 1% outlier-protected INT4 quantization (16.4% lab).',
    limit: 'sample_support · boundary_constraint',
    disproof: 'Unchecked self-training holds 86% recall over 10,000 storm frames with zero entropy collapse.',
  },
  {
    num: 'Unit 09',
    question: 'What breaks when visible light fails or an attacker prints a patch?',
    mechanism: 'Event/thermal/radar fusion (11.1% lab / 44.9% code) + C2PA hardware proof (0.0% lab).',
    limit: 'boundary_constraint · information',
    disproof: 'In heavy smoke, reliability-weighted RGB+radar misses the exact same obstacles as RGB alone.',
  },
  {
    num: 'Unit 10',
    question: 'Why does searching tools beat guessing once, and how do you avoid paying search cost twice?',
    mechanism: 'Agentic Geometric Perception 2612.06322 (16/16) + 3-Tier Adaptive Surgeon (94.03% cut).',
    limit: 'information · waiting_or_movement',
    disproof: 'Tier 1 cached recipes drift on repeated scenes and trigger Tier 3 fallback 95% of the time.',
  },
];

const IsoBlockDiagram: React.FC<{ labels: [string, string, string, string] }> = ({ labels }) => (
  <svg
    viewBox="0 0 460 220"
    style={{ width: '100%', height: 'auto', display: 'block' }}
    role="img"
    aria-label={`2.5D isometric architecture: ${labels.join(', ')}`}
  >
    <polygon points="22,126 84,156 84,108 22,78" fill="var(--sd-surface-2, var(--sand))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <polygon points="146,126 84,156 84,108 146,78" fill="var(--sd-surface, var(--page))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <polygon points="84,48 146,78 84,108 22,78" fill="var(--sd-paper, var(--paper))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <text x="84" y="82" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">{labels[0]}</text>

    <line x1="150" y1="102" x2="174" y2="102" stroke="currentColor" strokeWidth="1.5" />

    <polygon points="178,126 242,158 242,106 178,74" fill="var(--sd-accent, var(--rust))" fillOpacity="0.24" stroke="var(--sd-accent, var(--rust))" strokeWidth="1.6" />
    <polygon points="306,126 242,158 242,106 306,74" fill="var(--sd-accent, var(--rust))" fillOpacity="0.1" stroke="var(--sd-accent, var(--rust))" strokeWidth="1.6" />
    <polygon points="242,42 306,74 242,106 178,74" fill="var(--sd-accent, var(--rust))" fillOpacity="0.16" stroke="var(--sd-accent, var(--rust))" strokeWidth="1.6" />
    <text x="242" y="78" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--sd-accent, var(--rust))">{labels[1]}</text>

    <line x1="310" y1="102" x2="334" y2="102" stroke="var(--sd-accent, var(--rust))" strokeWidth="1.5" strokeDasharray="4 3" />

    <polygon points="338,126 392,152 392,108 338,82" fill="var(--sd-surface-2, var(--sand))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <polygon points="446,126 392,152 392,108 446,82" fill="var(--sd-surface, var(--page))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <polygon points="392,56 446,82 392,108 338,82" fill="var(--sd-paper, var(--paper))" stroke="var(--sd-ink, currentColor)" strokeWidth="1.4" />
    <text x="392" y="86" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">{labels[2]}</text>

    <text x="230" y="198" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="var(--sd-accent, var(--rust))">{labels[3]}</text>
  </svg>
);

export const ConferencePage: React.FC = () => {
  const [tab, setTab] = useState<TabId>('deck');
  const [slideIdx, setSlideIdx] = useState(0);
  const [showNotes, setShowNotes] = useState(true);

  const prev = useCallback(() => setSlideIdx((i) => Math.max(0, i - 1)), []);
  const next = useCallback(() => setSlideIdx((i) => Math.min(SLIDES.length - 1, i + 1)), []);

  useEffect(() => {
    if (tab !== 'deck') return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') next();
      else if (e.key === 'ArrowLeft') prev();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [tab, next, prev]);

  const slide = SLIDES[slideIdx]!;

  return (
    <section className="sl-page" data-testid="conference-page" aria-label="Visual & Physical AI 2026 Conference Suite">
      <header className="sl-card" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <div>
          <span className="sd-pill">VISUAL &amp; PHYSICAL AI 2026 · CONFERENCE SUITE</span>
          <h1 style={{ margin: '6px 0 4px' }}>From Flat Pixels to Verified 3D Action</h1>
          <p className="sl-muted" style={{ margin: 0 }}>
            4,073 CVPR 2026 papers · 8 Themes · 65 Subthemes · 236 Subtrends · Plain Everyday Words (Zero Background Needed)
          </p>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }} role="tablist" aria-label="Conference views">
          <button type="button" role="tab" aria-selected={tab === 'deck'} className={tab === 'deck' ? 'sl-btn sl-btn--primary' : 'sl-btn'} onClick={() => setTab('deck')}>
            12-Slide Keynote Deck
          </button>
          <button type="button" role="tab" aria-selected={tab === 'whitepaper'} className={tab === 'whitepaper' ? 'sl-btn sl-btn--primary' : 'sl-btn'} onClick={() => setTab('whitepaper')}>
            6-Chapter Whitepaper
          </button>
          <button type="button" role="tab" aria-selected={tab === 'course'} className={tab === 'course' ? 'sl-btn sl-btn--primary' : 'sl-btn'} onClick={() => setTab('course')}>
            10-Unit Course
          </button>
          <button type="button" role="tab" aria-selected={tab === 'atlas'} className={tab === 'atlas' ? 'sl-btn sl-btn--primary' : 'sl-btn'} onClick={() => setTab('atlas')}>
            Themes &amp; Trends (8 · 65 · 236)
          </button>
        </div>
      </header>

      {tab === 'deck' && (
        <div className="sl-card" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <span className="sd-pill">SLIDE {slide.num} / 12 · {slide.kicker}</span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <button type="button" className="sl-btn" onClick={() => setShowNotes((v) => !v)}>
                {showNotes ? 'Hide Talk Track' : 'Show Talk Track'}
              </button>
              <button type="button" className="sl-btn" onClick={prev} disabled={slideIdx === 0}>
                ← Prev
              </button>
              <button type="button" className="sl-btn" onClick={next} disabled={slideIdx === SLIDES.length - 1}>
                Next →
              </button>
              <button type="button" className="sl-btn" onClick={() => window.print()}>
                Export Handout
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 20, alignItems: 'center' }}>
            <div>
              <h2 style={{ margin: '0 0 8px' }}>
                {slide.title} <em>{slide.emphasis}</em>
              </h2>
              <p className="sl-muted" style={{ margin: '0 0 14px' }}>{slide.thesis}</p>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                {slide.metrics.map(([label, val]) => (
                  <div key={label} className="sl-kpi">
                    <strong>{val}</strong>
                    <span className="sl-muted">{label}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="sl-card">
              <IsoBlockDiagram labels={slide.visualLabels} />
            </div>
          </div>

          <p className="sl-muted" style={{ margin: 0, fontSize: 13 }}>{slide.footnote}</p>

          {showNotes && (
            <div className="sl-status-banner" role="note" aria-label="Presenter talk track">
              <strong>Presenter Talk Track (Slide {slide.num}):</strong> {slide.talkTrack}
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(130px, 1fr))', gap: 6 }}>
            {SLIDES.map((s, i) => (
              <button
                key={s.num}
                type="button"
                className={i === slideIdx ? 'sl-btn sl-btn--primary' : 'sl-btn'}
                onClick={() => setSlideIdx(i)}
              >
                {s.num} · {s.kicker.split('·')[0]?.trim()}
              </button>
            ))}
          </div>
        </div>
      )}

      {tab === 'whitepaper' && (
        <article className="sl-card" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <h2 style={{ margin: 0 }}>6-Chapter Plain-Language Whitepaper (Zero Background Needed)</h2>
            <button type="button" className="sl-btn" onClick={() => window.print()}>
              Print / Export PDF
            </button>
          </div>
          <div className="sl-status-banner">
            <strong>New Here? Start in 30 Seconds:</strong> A camera only records flat light dots on glass. It cannot measure meters, solid weight, or hidden walls. Every year, thousands of researchers meet at CVPR (4,073 computer vision papers in 2026) to solve those exact physical limits.
          </div>
          <div>
            <h3>§1 · 4,073 Papers &amp; Six Real Physical Limits</h3>
            <p>Every lasting advance removes one of six hard limits: missing light or camera angles, slow waiting, late feedback, thin training examples, hardware ceilings, or misleading test scores. Asking why five times down to physics replaces vague score praise with clear engineering.</p>
          </div>
          <div>
            <h3>§2 · Where Big Company Labs Crowd vs Where Open Gaps Stay Wide</h3>
            <p>Across 2,371 resolved papers, big labs crowd robot control (66.7%), screen-clicking agents (62.5%), image creation (40.2%), video (35.2%), and 3D shape (30.1%). Earth-watching sensors (11.1% lab share, 44.9% public code), weather and camera shift (3.2%), and attack defense (0.0%) stay wide open.</p>
          </div>
          <div>
            <h3>§3 · Live 3D Maps Without Running Out of Memory</h3>
            <p>Drawing the current 3D map beside every 4 to 8 live camera frames runs at 45.1 frames per second (41.1 at view 256). Dropping old local edge notes in 10 of 18 early layers cuts 94.44% of memory and holds 600 views under 12 GB. A closed-loop check catches 100% of long-loop seams.</p>
          </div>
          <div>
            <h3>§4 · Checking Geometry Tools With Code &amp; 5-Millisecond Saved Recipes</h3>
            <p>Writing short Python code to run focused geometry tools wins 16 of 16 3D math tests (5.8x motion tracking, 4.9x two-camera depth, 2.8° vs 65.7° on opposite building walls). Saving verified recipes runs repeated scenes in ~5 ms, cuts 94.03% of wait time, and catches 100% of single-photo drops (0.96x).</p>
          </div>
          <div>
            <h3>§5 · 20 ms Motor Stops, Flipped-Photo Checks &amp; Camera-Chip Seals</h3>
            <p>A 400 ms planner leaves 40 cm of blind robot travel; a separate 20 ms local loop checks motor force 50 times per second and clamps an 84-unit spike to 0. Flipped-photo checks catch blind text guessing. Radar pierces fog, and camera-chip fingerprints catch any 1-byte fake edit 100% of the time.</p>
          </div>
          <div>
            <h3>§6 · Four Clean Layers From Camera to Safe Action</h3>
            <p>Layer 1 captures and seals camera, heat, and radar streams. Layer 2 builds live 3D maps and locked light maps. Layer 3 runs 5 ms saved tool recipes and flipped-photo checks. Layer 4 enforces 20 ms motor stops and chains every file fingerprint to the next stage.</p>
          </div>
        </article>
      )}

      {tab === 'course' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 12 }}>
          {COURSE_UNITS.map((u) => (
            <div key={u.num} className="sl-card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <span className="sd-pill">{u.num} · {u.limit}</span>
              <h3 style={{ margin: 0 }}>{u.question}</h3>
              <p className="sl-muted" style={{ margin: 0 }}>{u.mechanism}</p>
              <p style={{ margin: 0, fontSize: 13 }}>
                <strong>Disproof test:</strong> {u.disproof}
              </p>
            </div>
          ))}
        </div>
      )}

      {tab === 'atlas' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="sl-card">
            <h2 style={{ margin: '0 0 6px' }}>Complete Vision Map · 8 Themes, 65 Subthemes &amp; 236 Subtrends</h2>
            <p className="sl-muted" style={{ margin: 0 }}>
              Every one of the 4,073 CVPR 2026 papers fits into 8 main themes, 65 subthemes, and 236 fine-grained subtrends. Reuse open models where big-lab share sits above 30%; build custom verification where big labs sit below 18%.
            </p>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
            {VISION_THEMES.map((t) => (
              <div key={t.name} className="sl-card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <span className="sd-pill">{t.stage}</span>
                  <span className="sl-muted" style={{ fontSize: 12 }}>{t.papers} papers</span>
                </div>
                <h3 style={{ margin: '4px 0 0' }}>{t.name}</h3>
                <p style={{ margin: 0, fontSize: 13 }}>
                  <strong>{t.subthemes} subthemes</strong> · <strong>{t.subtrends} subtrends</strong> · {t.lab} big-lab · {t.code} public code
                </p>
                <p className="sl-muted" style={{ margin: 0, fontSize: 13 }}>{t.highlight}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};

export default ConferencePage;
