import type { FundamentalLimit } from '@mehtama1234/signal-desk-ui/vision';
import type { ProductName, ReviewStatus } from '../api/types';
import type { MmlConceptId } from '../components/MmlConceptSvg';

export interface CvprWhyLadder {
  whatChanged: string;
  whyItHelps: string;
  whyThatMatters: string;
  simplePicture: string;
  disproofTest: string;
}

export interface CvprPillarRecord {
  id: string;
  conceptId: MmlConceptId;
  svgLabel: string;
  whyQuestion: string;
  plainAnswer: string;
  number: string;
  slug: string;
  title: string;
  shortTitle: string;
  paperCountLabel: string;
  labShareLabel: string;
  codeRateLabel: string;
  fundamentalLimit: FundamentalLimit;
  labId: string;
  labSummary: string;
  products: Array<ProductName | 'agentic'>;
  sourceSha256Prefix: string;
  inspectionScope: 'complete_source_read' | 'selected_sections_read';
  reviewStatus: ReviewStatus;
  claimsAllowed: false;
  whyLadder: CvprWhyLadder;
  crossFieldBenchmarks?: string[];
}

export const CVPR_2026_PILLARS: CvprPillarRecord[] = [
  {
    id: 'pillar-01',
    conceptId: 'pillar-01',
    svgLabel: 'Occluded coffee mug behind a laptop linked by open-word cues and desk context.',
    whyQuestion: 'Why can you name a mug hidden behind a laptop when a fixed box detector misses it?',
    plainAnswer:
      'A flat photo hides blocked parts, creating an information limit. Open words and desk context fill in the missing cues from the visible handle.',
    number: '01',
    slug: '01-perceive-object-grounding',
    title: 'Object Grounding & Open-Vocab Perception',
    shortTitle: 'Object Grounding',
    paperCountLabel: '277 papers',
    labShareLabel: '12.7% lab',
    codeRateLabel: '26.0% code',
    fundamentalLimit: 'information',
    labId: 'lab01',
    labSummary: 'Closed-vocab recall 29.0% -> Open-context 88.0%; occluded recall 0.0% -> 68.8% (+59 pts)',
    products: ['spatial', 'verify'],
    sourceSha256Prefix: '6364ccb9b0c8',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Shifted from fixed-label box detectors trained on closed class lists to open-vocabulary grounding and promptable mask outlining backed by shared self-supervised features.',
      whyItHelps:
        'Comparing visual regions against language descriptions and surrounding scene context supplies missing identity cues for unseen categories and partially blocked objects.',
      whyThatMatters:
        'A single camera frame discards depth and hidden surfaces. Without cross-region context or open word grounding, identifying unfamiliar or occluded objects hits a hard information limit.',
      simplePicture:
        'Imagine spotting a coffee mug behind a laptop on a cluttered desk. You only see the curved handle, yet the desk context and your word memory let you name the whole mug.',
      disproofTest:
        'Suppose a closed-label box detector matched open-word grounding on unseen names and heavy occlusion without extra labels. Then context and word cues would not explain the gain.',
    },
  },
  {
    id: 'pillar-02',
    conceptId: 'pillar-02',
    svgLabel: 'Single-view scale ambiguity contrasted with two-view calibrated metric parallax.',
    whyQuestion: 'Why does one photo hide true size, while two calibrated views lock metric scale?',
    plainAnswer:
      'One uncalibrated photo mixes object size with camera distance, hitting an information limit. Two calibrated viewpoints triangulate real meters directly.',
    number: '02',
    slug: '02-threed-geometry-splatting',
    title: '3D Geometry & Gaussian Splatting',
    shortTitle: '3D Geometry & 3DGS',
    paperCountLabel: '1,126 papers',
    labShareLabel: '30.1% lab',
    codeRateLabel: '25.0% code',
    fundamentalLimit: 'information',
    labId: 'lab02',
    labSummary: 'Single-view MAE 2.338m -> 2-view 0.05m (46.8x cut); splat vs raymarch 49.15x op speedup',
    products: ['spatial'],
    sourceSha256Prefix: '4a1112db5a56',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Moved from single-view depth regression and iterative ray-marching neural fields to feed-forward multi-view 3D Gaussian Splatting with explicit camera calibration checks.',
      whyItHelps:
        'Triangulating across calibrated viewpoints recovers true metric scale while projecting Gaussian primitives directly avoids dense volumetric ray sampling.',
      whyThatMatters:
        'A single uncalibrated image cannot separate object size from camera distance, hitting a fundamental information limit for metric reconstruction.',
      simplePicture:
        'Close one eye and reach for a hanging ring: you guess its distance. Open both eyes from two known positions and parallax locks in the true distance immediately.',
      disproofTest:
        'If an uncalibrated single-view model recovered metric scale under arbitrary zoom shifts without multi-view parallax, the information limit would not bind.',
    },
  },
  {
    id: 'pillar-03',
    conceptId: 'pillar-03',
    svgLabel: 'Dense all-to-all frame attention web compared against sparse storyboard anchor frames.',
    whyQuestion: 'Why do long video models choke on memory when every frame checks every other frame?',
    plainAnswer:
      'All-to-all frame checks grow quadratically, hitting a waiting_or_movement wall in chip memory. Sparse anchor frames keep story links intact with far less traffic.',
    number: '03',
    slug: '03-video-temporal-world-models',
    title: 'Video & Temporal World Models',
    shortTitle: 'Video World Models',
    paperCountLabel: '731 papers',
    labShareLabel: '35.2% lab',
    codeRateLabel: '24.4% code',
    fundamentalLimit: 'waiting_or_movement',
    labId: 'lab03',
    labSummary: 'At 7.5s (30k tokens), R=4 hybrid anchors cut attention 15.47x (57.6 -> 3.72 GOPS) & memory 1.8 GB -> 0.11 GB (16.36x)',
    products: ['studio', 'reflex'],
    sourceSha256Prefix: '34787ffb1acb',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Replaced dense all-to-all space-time comparisons with sparse global anchor patterns, 3D space-time compression, and action-conditioned world models predicting future states in compressed space.',
      whyItHelps:
        'Reducing the number of pairwise tile comparisons and predicting dynamics in a compact code cuts memory traffic per frame while keeping long-range temporal links intact.',
      whyThatMatters:
        'Self-attention across space and time grows quadratically with clip length. It consumes over 76% of compute in Wan2.1 1.3B, hitting a hard waiting_or_movement wall in chip bandwidth and memory.',
      simplePicture:
        'Imagine editing a 10-minute movie where every frame must phone every other frame to check continuity. Instead, you keep a clean storyboard summary and only call key anchor frames directly.',
      disproofTest:
        'Suppose full pairwise frame checks scaled linearly to 60-second HD clips on one consumer chip without memory crashes. Then waiting_or_movement would not be the binding limit.',
    },
  },
  {
    id: 'pillar-04',
    conceptId: 'pillar-04',
    svgLabel: 'Receipt text pinned to coordinates and tested by masking out the cited region.',
    whyQuestion: 'Why do fluent vision models still invent details that are not in the image?',
    plainAnswer:
      'Next-word rewards favor smooth prose over pixel truth, creating an incentive_or_proxy_gap. Masking the cited box proves whether the answer truly reads those pixels.',
    number: '04',
    slug: '04-vlm-grounded-reasoning',
    title: 'VLM Grounded Reasoning',
    shortTitle: 'VLM Grounding',
    paperCountLabel: '628 papers',
    labShareLabel: '29.7% lab (GUI 62.5%)',
    codeRateLabel: '26.8% code',
    fundamentalLimit: 'incentive_or_proxy_gap',
    labId: 'lab04',
    labSummary: 'Counterfactual hallucination 28.4% -> 0.4%; exact count 33.2% -> 89.6% (250 trials)',
    products: ['verify'],
    sourceSha256Prefix: '46b7ff21d473',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Required vision-language models to pin every factual claim to normalized pixel coordinates and survive a counterfactual crop-mask swap test before surfacing as a grounded candidate.',
      whyItHelps:
        'Masking the cited region tests whether the answer depends on actual image pixels rather than memorized text priors, catching fluent hallucinations before downstream use.',
      whyThatMatters:
        'Standard next-token rewards optimize plausible prose instead of pixel-level truth, creating an incentive_or_proxy_gap where fluent text outscores grounded accuracy.',
      simplePicture:
        'Like asking a witness to point to the exact line on a receipt and covering that line to check whether their answer changes.',
      disproofTest:
        'If an ungrounded VLM passed counterfactual region-swap checks at the same rate as box-pinned verification, the proxy gap would not explain hallucination drops.',
    },
  },
  {
    id: 'pillar-05',
    conceptId: 'pillar-05',
    svgLabel: 'Fifty-step curved diffusion path compared against a four-step straight rectified flow.',
    whyQuestion: 'Why can straight-line image generation finish in 4 steps instead of 50 curved steps?',
    plainAnswer:
      'Every extra pass moves full model weights across chip memory, hitting a waiting_or_movement ceiling. Straight velocity paths take large strides cleanly in four steps.',
    number: '05',
    slug: '05-generation-controllable-pixels',
    title: 'Controllable Generation & Rectified Flow',
    shortTitle: 'Rectified Flow Studio',
    paperCountLabel: '588 papers',
    labShareLabel: '40.2% lab',
    codeRateLabel: '22.8% code',
    fundamentalLimit: 'waiting_or_movement',
    labId: 'lab05',
    labSummary: 'Curved 4-step error 0.4712 (50-step 0.0377) vs Rectified Flow 4-step 0.0 (12.5x fewer passes)',
    products: ['studio'],
    sourceSha256Prefix: '5a39cdd3f215',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Straightened noisy-to-clean generation trajectories with rectified flow matching and locked spatial control guides with C2PA provenance signing.',
      whyItHelps:
        'Straight velocity fields stay accurate across large solver steps, cutting sequential denoising passes from 50 down to 4 without drifting off spatial layout guides.',
      whyThatMatters:
        'Every extra iterative denoising step forces a full memory-bound pass through model weights, hitting a waiting_or_movement latency ceiling for interactive creative studios.',
      simplePicture:
        'Walking along a straight hallway takes four strides to cross a room; following a winding maze requires fifty short steps to avoid hitting walls.',
      disproofTest:
        'If curved diffusion schedules matched 4-step rectified flow error without extra passes, path straightness would not drive the 12.5x step reduction.',
    },
  },
  {
    id: 'pillar-06',
    conceptId: 'pillar-06',
    svgLabel: 'Delayed 400 ms remote control swerve contrasted with a 20 ms local loop and SAFE_HOLD wall.',
    whyQuestion: 'Why does steering a robot over a cloud link turn tiny bumps into wild swerves?',
    plainAnswer:
      'Late corrections arrive out of phase with motion, hitting a feedback_or_delay limit. A 20 ms local loop damps motion while SAFE_HOLD stops faults.',
    number: '06',
    slug: '06-embodied-vision-action',
    title: 'Embodied Vision & Dual-System VLA',
    shortTitle: 'Embodied Reflex VLA',
    paperCountLabel: '65 papers',
    labShareLabel: '27.8% lab (robot 66.7%)',
    codeRateLabel: '24.6% code',
    fundamentalLimit: 'feedback_or_delay',
    labId: 'lab06',
    labSummary: '20 ms local loop converges to 0.0 error (max overshoot 0.5) vs 400 ms cloud loop overshoot 16.5908',
    products: ['reflex'],
    sourceSha256Prefix: 'c6faf39434fd',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Decoupled a 50 Hz (<=20 ms) deterministic local System-1 motor controller from a slower System-2 planner (<=200 ms) behind a non-compensatory SAFE_HOLD interlock.',
      whyItHelps:
        'Closing the actuator loop locally keeps phase lag small enough to damp disturbances immediately, while SAFE_HOLD halts motion whenever either budget or kinematic bounds breach.',
      whyThatMatters:
        'Network round-trips and slow reasoning models inject phase lag into physical feedback loops, hitting a feedback_or_delay instability boundary where corrections amplify oscillation.',
      simplePicture:
        'Try steering a car through a half-second video delay. Every small turn overshoots into a swerve, whereas local reflexes keep the wheel steady.',
      disproofTest:
        'Suppose a 400 ms remote loop damped step disturbances with zero overshoot on the same plant as a 20 ms loop. Then feedback_or_delay would not limit control.',
    },
  },
  {
    id: 'pillar-07',
    conceptId: 'pillar-07',
    svgLabel: 'Ten labeled examples adapted via INT4 compression behind a drift rollback gate.',
    whyQuestion: 'Why do field models break in new weather when trained only on a static label set?',
    plainAnswer:
      'Static labels miss rare shifts, hitting a sample_support limit. Unlabeled adaptation with INT4 weight packing and rollback keeps field cameras accurate.',
    number: '07',
    slug: '07-learning-scarce-data-efficiency',
    title: 'Scarce-Data Learning, TTA & INT4',
    shortTitle: 'Scarce-Data TTA & INT4',
    paperCountLabel: '117 papers',
    labShareLabel: '16.4% lab',
    codeRateLabel: '27.4% code',
    fundamentalLimit: 'sample_support',
    labId: 'lab07',
    labSummary: 'Shifted-domain acc 81.3% -> TTA FP32 98.7% -> TTA INT4 97.7% (-1.0% drop, 8.0x weight compression)',
    products: ['edge', 'atlas'],
    sourceSha256Prefix: '379f36f4c158',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Combined self-supervised pretraining, synthetic data flywheels, test-time adaptation with memory protection, and low-precision number compression (FP8/FP4/INT4) to cut label and compute requirements.',
      whyItHelps:
        'Extracting structure from unlabeled or simulated data supplies missing coverage without human labeling, while preserving key weights stops new updates from overwriting earlier knowledge.',
      whyThatMatters:
        'Real deployments constantly encounter rare corner cases and shifting environments with zero fresh human labels. This hits a sample_support limit that brute-force labeling cannot cover.',
      simplePicture:
        'Imagine studying for a field exam with only ten practice sheets. Rather than memorizing those pages, you learn the rules, build your own drills, and pack a pocket guide.',
      disproofTest:
        'Suppose a static small-label model matched adapted INT4 models under severe domain shift. Then unlabeled support and drift adaptation would not drive the gain.',
    },
  },
  {
    id: 'pillar-08',
    conceptId: 'pillar-08',
    svgLabel: 'Blurred RGB camera contrasted with sharp event-radar sensing and a C2PA cryptographic seal.',
    whyQuestion: 'Why do color cameras fail in fast blur and fog while event sensors and digests hold?',
    plainAnswer:
      'Standard frames and unsigned pixels break physical and trust boundary_constraint limits. Event sensors pierce blur while C2PA hashes catch single-byte tampering.',
    number: '08',
    slug: '08-frontier-sensors-trust',
    title: 'Frontier Sensors, Provenance & Trust',
    shortTitle: 'Sensors, Shield & Atlas',
    paperCountLabel: '438 papers',
    labShareLabel: '17.2% lab (Earth obs 44.9% code)',
    codeRateLabel: '35.3%–44.9% code',
    fundamentalLimit: 'boundary_constraint',
    labId: 'lab08',
    labSummary: 'Event camera cuts 10 px/ms motion blur 100.0 px -> 0.5 px (200x sharper); 100% single-byte C2PA tamper detection',
    products: ['edge', 'shield', 'atlas'],
    sourceSha256Prefix: '76cfe340984d',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Paired non-RGB physical sensors (event cameras, SAR, multispectral Earth observation) with cryptographic C2PA manifest verification and prompt-injection quarantine firewalls.',
      whyItHelps:
        'Recording microsecond brightness changes or radar backscatter removes shutter-blur and cloud-cover blind spots, while hashing raw payload bytes catches single-byte tampering.',
      whyThatMatters:
        'Standard RGB frames and unsigned pixel pipelines fail hard physical and security boundary_constraint limits under high-speed motion, weather occlusion, or adversarial overlays.',
      simplePicture:
        'A tamper-evident wax seal on an envelope paired with a radar scope that sees through fog where ordinary headlights only reflect glare.',
      disproofTest:
        'If a standard 30 fps RGB camera matched event-camera deblurring at 10 px/ms and caught single-byte edits without digests, boundary_constraint enforcement would be unnecessary.',
    },
  },
  {
    id: 'pillar-09',
    conceptId: 'pillar-09',
    svgLabel: 'Fixed ray fooled by glass reflection compared against a two-corner re-shoot with residual check.',
    whyQuestion: 'Why does a fixed vision pipeline fail on glass glare while a surveyor re-shoots?',
    plainAnswer:
      'Fixed pipelines keep flawed cues when scenes break assumptions, hitting an information limit. Inspecting residuals lets sandboxed code switch cues and re-shoot.',
    number: '09',
    slug: '09-cross-field-agentic-procedure-search',
    title: 'Agentic Test-Time Procedure Search & Code-as-Action-Interface',
    shortTitle: 'Survey 09: Agentic Search',
    paperCountLabel: '46 CVPR + 6 cross-field 2026',
    labShareLabel: 'ADR-005 Live Gate',
    codeRateLabel: 'Lab 09 verified',
    fundamentalLimit: 'information',
    labId: 'lab09',
    labSummary:
      'Reflection EPE 10.147 px (fixed) vs 2.751 px (expert oracle) vs 0.357 px (agentic search: 28.44x vs fixed, 7.71x vs oracle); 100.0% (100/100) single-view scale failures caught by Invariant 4',
    products: ['agentic', 'spatial', 'reflex'],
    sourceSha256Prefix: '1511d36fd17c',
    inspectionScope: 'complete_source_read',
    reviewStatus: 'draft_awaiting_meaning_review',
    claimsAllowed: false,
    whyLadder: {
      whatChanged:
        'Replaced fixed feed-forward pipelines and static expert routers with a sandboxed coding loop. The loop writes, runs, inspects, and revises a sample-specific program using vision models as tools.',
      whyItHelps:
        'Real inputs often break built-in assumptions, such as reflections on dark glass. Inspecting intermediate renders lets the program switch cues and compose geometric steps instead of keeping the first flawed output.',
      whyThatMatters:
        'Real scenes break pre-baked assumptions unpredictably. Without picking which physical cues carry signal for each input and checking residuals, any fixed pipeline hits a hard information limit.',
      simplePicture:
        'Think of a land surveyor arriving at an odd lot. Instead of taking one blind reading from the truck, they pick the right instrument and re-shoot from a second corner when readings disagree.',
      disproofTest:
        'Compare per-sample search against both a per-sample model oracle and one fixed agent program. If gains vanish against either baseline, or hold without cross-checks on single-view depth, the thesis fails.',
    },
    crossFieldBenchmarks: [
      'Agentic Geometric Perception (arXiv:2612.06322): beats strongest baseline in 15/16 settings (up to 5.8x), beats per-sample expert oracle in 12/15, beats fixed agent program in 13/15.',
      'SpatialClaw (arXiv:2606.13673, NeurIPS 2026): 59.9% avg across 20 3D/4D benchmarks (+11.2 pts over structured tool-calling).',
      'Agentic Hill Climbing (arXiv:2612.05579): LIBERO-Plus 66% -> 90%, RoboCasa 61% -> 74% with real-time deployment preserved (online_50hz_agent_in_loop: false).',
    ],
  },
];
