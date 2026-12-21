import React, { useCallback, useEffect, useState } from 'react';

type TabId = 'deck' | 'whitepaper' | 'course';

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
    title: 'From flat pixels to verified 3D action:',
    emphasis: 'six physical walls explain the whole field.',
    thesis:
      'Auditing 4,073 CVPR 2026 papers, 8 SIGGRAPH pillars, ReCoSplat, and Agentic Geometric Perception shows every lasting advance removes one of six concrete limits.',
    metrics: [
      ['CVPR Papers', '4,073'],
      ['Subthemes', '65'],
      ['SIGGRAPH Pillars', '8'],
      ['Zero-GPU Labs', '11 / 11'],
    ],
    visualLabels: ['Capture + C2PA', 'ReCoSplat 3DGS', '3-Tier Surgeon', '50 Hz SAFE_HOLD'],
    footnote: 'Evidence pinned across CVPR 2026, SIGGRAPH 2026, arXiv:2603.09968, and arXiv:2612.06322.',
    talkTrack:
      'Open with the map: organize 4,000+ papers around six physical walls—information, waiting, feedback delay, sample support, boundary constraints, and proxy gaps.',
  },
  {
    num: '02',
    kicker: 'FIRST PRINCIPLES · THE 5-WHY LENS',
    title: 'Never accept vague score praise as an answer:',
    emphasis: 'climb five whys until you hit physics.',
    thesis:
      'A single photo erases depth scale. A 400 ms planner lets a fast robot wrist travel 40 cm blind. Naming the exact physical wall turns vague research into clear engineering.',
    metrics: [
      ['Fundamental Limits', '6'],
      ['Why-Ladder Rungs', '5'],
      ['Course Concepts', '20'],
      ['Disproof Tests', '20'],
    ],
    visualLabels: ['Info & Support', 'Wait & Delay', 'Bounds & Proxy', '5-Why -> Disproof'],
    footnote: 'Every mechanism carries an explicit failure boundary and disproof test.',
    talkTrack:
      'Walk through HAMMER single-view scale (0.96x): perspective divides size by distance—no prompt can invent missing stereo rays.',
  },
  {
    num: '03',
    kicker: 'STRATEGIC LANDSCAPE · BUILD VS ADOPT',
    title: 'Industrial labs crowd generation and robotics,',
    emphasis: 'leaving shift, sensing, and shields wide open.',
    thesis:
      'Across 2,371 resolved affiliations, labs hold 66.7% of robot control and 62.5% of GUI agents, yet only 3.2% of domain-shift perception and 0.0% of adversarial defense.',
    metrics: [
      ['Robot Control', '66.7%'],
      ['GUI Agents', '62.5%'],
      ['Domain Shift', '3.2%'],
      ['Adversarial', '0.0%'],
    ],
    visualLabels: ['Robot 66.7%', 'GUI 62.5%', 'Shift 3.2%', 'Adversarial 0.0%'],
    footnote: 'Adopt open weights above 30% lab share; build durable moats below 15%.',
    talkTrack:
      'Point out Earth Observation: 11.1% industrial lab share with 44.9% open code release—an open-moat build lane.',
  },
  {
    num: '04',
    kicker: 'PERCEPTION & 3D SCALE WALL',
    title: 'Part clues recover blocked objects,',
    emphasis: 'but one view still cannot measure meters.',
    thesis:
      'Part-aware grouping rescues occluded boxes while feed-forward 3D splats cut setup from 30 minutes to milliseconds—yet exact centimeters still require two views or a ruler.',
    metrics: [
      ['3D Lab Share', '30.1%'],
      ['Perception Lab', '12.7%'],
      ['HAMMER Mono', '0.96x'],
      ['Stereo Gain', '4.9x'],
    ],
    visualLabels: ['Blocked Pixels', 'Part Spacing', '2-View Scale', '4.9x vs 0.96x'],
    footnote: 'Information limit: code cannot manufacture stereo parallax missing from one photo.',
    talkTrack:
      'A 10 cm box 1 meter away and a 100 cm box 10 meters away hit the exact same pixels because perspective divides size by distance.',
  },
  {
    num: '05',
    kicker: 'ONLINE 3D WORLDS · RECOSPLAT (2603.09968)',
    title: 'Render your own 3D map back into the model',
    emphasis: 'and trim early KV layers by 94.44%.',
    thesis:
      'ReCoSplat ingests 4–8 unposed views per chunk, compares live pixels against rendered Gaussians at 45.1 FPS, and drops 10/18 early KV layers to hold 600 views under 12 GiB.',
    metrics: [
      ['Online Speed', '45.1 FPS'],
      ['At View 256', '41.1 FPS'],
      ['VRAM @ 600v', '<12 GiB'],
      ['DL3DV PSNR', '22.10 dB'],
    ],
    visualLabels: ['4-8 Live Views', '10/18 KV Cut', 'Live 3DGS Map', '45.1 FPS Loop'],
    footnote: 'Append-only loop-closure drift (-0.91 dB) is caught 100% by Invariant 4.',
    talkTrack:
      'Highlight Lab 10: append-only chunks need retroactive repair on hard closed loops; Invariant 4 flags them deterministically.',
  },
  {
    num: '06',
    kicker: 'VIDEO & WORLD MODELS',
    title: 'Sparse keyframe anchors cut O(T²) cost,',
    emphasis: 'while contact gates catch ghost physics.',
    thesis:
      'Local windows plus pinned anchor frames remember objects past 10 seconds linearly, while rigid-body contact checks catch solid objects clipping through walls.',
    metrics: [
      ['Video Lab Share', '35.2%'],
      ['Attention Cost', 'O(T)'],
      ['Contact Pixels', '<1%'],
      ['Overlap Limit', '0 mm'],
    ],
    visualLabels: ['Local Window', 'Pinned Anchors', '0 mm Contact', 'O(T) Physics'],
    footnote: 'Proxy-gap limit: crisp pixels can still score 38% on solid-contact checks.',
    talkTrack:
      'The overlapping rim is under 1% of pixels, so average frame error barely moves when a ball passes through a brick wall.',
  },
  {
    num: '07',
    kicker: 'GROUNDED VLMS & GUI AGENTS',
    title: 'Swap the picture under the same question',
    emphasis: 'to catch models guessing from text memory.',
    thesis:
      'Counterfactual image swaps expose language shortcuts immediately, while GUI agents tie every spoken action to verified [x1, y1, x2, y2] screen boxes before clicking.',
    metrics: [
      ['VLM Lab Share', '29.7%'],
      ['GUI Agents Lab', '62.5%'],
      ['Swap Rule', 'Both Right'],
      ['Unverified Click', 'Blocked'],
    ],
    visualLabels: ['Original Frame', 'Swapped Frame', 'Box [x1..y2]', 'Both Must Flip'],
    footnote: 'Single-image quizzes reward memorized text facts rather than visual reading.',
    talkTrack:
      'If a factory valve is closed 94% of the time, guessing closed scores 94%; pairing an open-valve photo catches blind guessing on the first try.',
  },
  {
    num: '08',
    kicker: 'CONTROLLABLE GENERATION & SIGGRAPH 2026',
    title: 'Straighten the flow path to four steps',
    emphasis: 'and lock geometry with explicit control passes.',
    thesis:
      'Rectified flow cuts sequential passes from 50 to 4 (12.5x fewer hops), while Lumen Graphics locks albedo, normals, roughness, and light passes so relighting never warps silhouettes.',
    metrics: [
      ['Generation Lab', '40.2%'],
      ['Steps Cut', '50 -> 4'],
      ['Control Passes', '4 Maps'],
      ['Lumen Tests', '210 Pass'],
    ],
    visualLabels: ['4 Flow Steps', 'Normals+Albedo', 'Locked Mesh', '12.5x · 98% IoU'],
    footnote: 'Straight velocity fields cut latency; explicit passes lock geometry.',
    talkTrack:
      'Along a curved path, large steps overshoot and blur edges; along a straightened velocity path, 4 big steps land directly on sharp pixels.',
  },
  {
    num: '09',
    kicker: 'PHYSICAL AI · DUAL-SYSTEM ROBOTICS',
    title: 'Slow planners think at 2 Hz;',
    emphasis: 'hard 50 Hz SAFE_HOLD reflexes protect hardware.',
    thesis:
      'A 400 ms VLA cannot stabilize a moving arm. Decoupling planning from a deterministic 20 ms reflex loop clamps 84 Nm overloads straight to 0 Nm SAFE_STOP.',
    metrics: [
      ['VLA Cycle', '400 ms'],
      ['SAFE_HOLD', '20 ms'],
      ['Torque Clamp', '84 -> 0 Nm'],
      ['Robot Lab', '66.7%'],
    ],
    visualLabels: ['2 Hz VLA Goal', '20 ms Watchdog', '0 Nm SAFE_STOP', 'Hard HAL Clamp'],
    footnote: 'Soft training penalties never replace hard HAL torque clamps.',
    talkTrack:
      'At 1 meter per second, a 400 ms planner leaves 40 cm of blind wrist travel; a 20 ms local loop stops force spikes before hardware breaks.',
  },
  {
    num: '10',
    kicker: 'EDGE, NON-RGB SENSING & C2PA SHIELDS',
    title: 'Fuse thermal and radar through smoke,',
    emphasis: 'and sign every pixel at capture with C2PA.',
    thesis:
      'Anchor-replayed TTA stops edge drift, 1% outlier protection rescues INT4 recall, thermal/radar/event sensors pierce fog, and hardware C2PA hashes catch 1-byte tampers deterministically.',
    metrics: [
      ['FP16 -> INT4', '4.0x RAM'],
      ['Earth Obs Code', '44.9%'],
      ['Adversarial Lab', '0.0%'],
      ['C2PA Catch', '100%'],
    ],
    visualLabels: ['Event / Radar', 'INT4 + 1% FP16', 'C2PA Ed25519', '100% Tamper'],
    footnote: 'Adversarial defense at 0.0% lab share is the widest open safety gap in CVPR 2026.',
    talkTrack:
      'Math beats guessing: passive fake detectors chase generators forever; C2PA hashes catch 1-byte edits immediately.',
  },
  {
    num: '11',
    kicker: 'FRONTIER CAPSTONE · AGP (2612.06322)',
    title: 'Writing code to compose specialist vision tools',
    emphasis: 'beats one-shot guessing on 16 of 16 tasks.',
    thesis:
      'Agentic Geometric Perception cuts non-overlapping building error from 65.7° to 2.8°, multiplies optical flow 5.8x and stereo 4.9x, reusing GeoCalib 99% and FoundationStereo 100%.',
    metrics: [
      ['Opus 5.5 Wins', '16 / 16'],
      ['Astra / Argon', '15 / 14'],
      ['Building Err', '2.8° vs 65.7°'],
      ['Flow Gain', '5.8x'],
    ],
    visualLabels: ['GeoCalib 99%', 'Stereo 100%', 'MediaPipe 84%', '16/16 Wins'],
    footnote: 'Physical geometry shares universal invariants—gravity verticality solves multiple tasks.',
    talkTrack:
      'Nobody labeled FoundationStereo as a view-synthesis tool, yet the agent picks it 100% of the time.',
  },
  {
    num: '12',
    kicker: 'PRODUCTION SYNTHESIS · 3-TIER SURGEON',
    title: 'Cache verified tool recipes in Tier 1,',
    emphasis: 'cut 94.03% latency, and guard every dip.',
    thesis:
      'Sightline ADR-007 and Lumen ADR-005 distill Tier 3 agentic wins into a ~5 ms Skill Bank, escalate novel scenes only, and enforce an Anti-Degradation Guard catching 100% of regressions.',
    metrics: [
      ['Latency Saved', '94.03%'],
      ['Tier 1 Speed', '~5 ms'],
      ['Guard Catch', '100%'],
      ['Fleet Tests', '600+'],
    ],
    visualLabels: ['Tier 1 ~5 ms', 'Tier 2 1-Shot', 'Tier 3 Search', '100% Guard'],
    footnote: 'Verified across Sightline Vision OS, Lumen Graphics OS, and 11 Zero-GPU labs.',
    talkTrack:
      'Close with the practical builder rule: distill verified search into Tier 1, lock the guard, and ship.',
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
    mechanism: 'Part-aware occlusion grouping + CVPR Domain-Shift Lab Gap (3.2% lab share).',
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
            4,073 CVPR 2026 papers · 65 subthemes · SIGGRAPH 2026 · ReCoSplat · AGP 2612.06322 · 11 Zero-GPU Labs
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
            <h2 style={{ margin: 0 }}>6-Chapter Technical Whitepaper Monograph</h2>
            <button type="button" className="sl-btn" onClick={() => window.print()}>
              Print / Export PDF
            </button>
          </div>
          <div>
            <h3>§1 · 4,073 Papers &amp; Six Physical Limits</h3>
            <p>Every lasting advance removes one of six walls: information, waiting/movement, feedback delay, sample support, boundary constraints, or proxy gaps. Climbing five whys down to physics replaces vague score praise with falsifiable engineering.</p>
          </div>
          <div>
            <h3>§2 · Where Industrial Labs Build vs Where Open Moats Live</h3>
            <p>Across 2,371 resolved affiliations, labs concentrate in Robot Control (66.7%), GUI Agents (62.5%), Generation (40.2%), Video (35.2%), and 3D Geometry (30.1%)—leaving Earth Observation (11.1% lab / 44.9% open code), Domain-Shift Perception (3.2%), and Adversarial Defense (0.0%) wide open.</p>
          </div>
          <div>
            <h3>§3 · Live 3D Worlds Without Memory Blowup (ReCoSplat · arXiv:2603.09968)</h3>
            <p>Causal 4–8 view render-and-compare runs at 45.1 FPS (41.1 FPS at view 256), while truncating 10 of 18 early KV layers (94.44% cut) keeps 600 views under 12 GiB VRAM. Append-only loop-closure drift (-0.91 dB) is caught 100% by Invariant 4.</p>
          </div>
          <div>
            <h3>§4 · Test-Time Tool Search &amp; The 3-Tier Adaptive Surgeon (arXiv:2612.06322)</h3>
            <p>Claude Opus 5.5 wins 16/16 geometric tasks and GPT-6 Astra wins 15/16 (5.8x flow, 4.9x stereo, 2.8° vs 65.7° non-overlapping buildings). Caching verified wins in the 3-Tier Surgeon saves 94.03% latency and catches 100% of HAMMER single-view dips (0.96x).</p>
          </div>
          <div>
            <h3>§5 · 50 Hz SAFE_HOLD Reflex, Swap Gates &amp; Non-RGB C2PA Shields</h3>
            <p>Decoupling 400 ms semantic planning from a 20 ms SAFE_HOLD watchdog clamps 84 Nm overloads to 0 Nm SAFE_STOP. Counterfactual swaps catch text shortcuts; thermal/radar fusion and C2PA hardware hashes close fog and tampering gaps.</p>
          </div>
          <div>
            <h3>§6 · Sightline × Lumen Four-Plane Architecture</h3>
            <p>Plane 1 signs multi-band capture; Plane 2 streams causal 3DGS and explicit relight graphs; Plane 3 runs the 3-Tier Adaptive Surgeon; Plane 4 enforces 50 Hz SAFE_HOLD and Merkle audit receipts.</p>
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
    </section>
  );
};

export default ConferencePage;
