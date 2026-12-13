import type { FundamentalLimit } from '@mehtama1234/signal-desk-ui/vision';
import type { MmlConceptId } from '../components/MmlConceptSvg';

export type ProductMmlId =
  | 'spatial'
  | 'studio'
  | 'verify'
  | 'reflex'
  | 'edge'
  | 'shield'
  | 'atlas'
  | 'flywheel'
  | 'agentic';

export interface ProductMmlSpec {
  id: ProductMmlId;
  eyebrow: string;
  whyQuestion: string;
  plainAnswer: string;
  fundamentalLimit: FundamentalLimit;
  disproofTest: string;
  conceptId: MmlConceptId;
  svgLabel: string;
  pillarId: string;
}

export const PRODUCT_MML: Record<ProductMmlId, ProductMmlSpec> = {
  spatial: {
    id: 'spatial',
    eyebrow: 'Sightline Spatial · Multi-View 3DGS',
    whyQuestion: 'Why does one photo hide true size, while two calibrated cameras lock it in?',
    plainAnswer:
      'One flat photo cannot tell a close toy from a far truck. Two known camera views triangulate exact depth, removing this information limit.',
    fundamentalLimit: 'information',
    disproofTest:
      'If one uncalibrated photo measured true meters across arbitrary zoom shifts, the information limit would not hold.',
    conceptId: 'spatial',
    svgLabel: 'Single-view scale ambiguity compared against calibrated two-view metric parallax.',
    pillarId: 'pillar-02',
  },
  studio: {
    id: 'studio',
    eyebrow: 'Sightline Studio · Rectified Flow & Guides',
    whyQuestion: 'Why does straight-path generation need 4 passes instead of 50 winding steps?',
    plainAnswer:
      'Curved paths force fifty tiny hops through model weights. Straight velocity paths cross in four locked strides, cutting this waiting_or_movement wall.',
    fundamentalLimit: 'waiting_or_movement',
    disproofTest:
      'If curved diffusion schedules matched 4-step straight-flow layout accuracy without extra passes, path straightness would not explain the speedup.',
    conceptId: 'studio',
    svgLabel: 'Fifty-step winding diffusion path compared against a four-step straight rectified flow.',
    pillarId: 'pillar-05',
  },
  verify: {
    id: 'verify',
    eyebrow: 'Sightline Verify · Counterfactual Grounding',
    whyQuestion: 'Why do fluent vision answers still miss the exact line on a receipt?',
    plainAnswer:
      'Text rewards favor smooth prose over real pixels, creating an incentive_or_proxy_gap. Masking the cited box checks whether the answer truly changes.',
    fundamentalLimit: 'incentive_or_proxy_gap',
    disproofTest:
      'If an ungrounded model passed pixel-mask swap checks at the same rate as box-pinned models, the proxy gap would not explain hallucinations.',
    conceptId: 'verify',
    svgLabel: 'Receipt region pinned to coordinates and masked to test if the answer changes.',
    pillarId: 'pillar-04',
  },
  reflex: {
    id: 'reflex',
    eyebrow: 'Sightline Reflex · Dual-Speed Motor Loop',
    whyQuestion: 'Why does steering through a cloud delay turn tiny bumps into wild swerves?',
    plainAnswer:
      'Late corrections arrive after the robot has moved, hitting a feedback_or_delay limit. A 20 ms local loop damps motion while SAFE_HOLD stops faults.',
    fundamentalLimit: 'feedback_or_delay',
    disproofTest:
      'If a 400 ms remote loop damped sudden pushes with zero overshoot on the same robot, feedback_or_delay would not be binding.',
    conceptId: 'reflex',
    svgLabel: 'Delayed 400 ms swerve wave contrasted with a damped 20 ms local loop and SAFE_HOLD wall.',
    pillarId: 'pillar-06',
  },
  edge: {
    id: 'edge',
    eyebrow: 'Sightline Edge · Field TTA & INT4',
    whyQuestion: 'Why do field cameras fail in new weather when trained only on static labels?',
    plainAnswer:
      'Static labels miss rare field shifts, hitting a sample_support limit. Unlabeled adaptation with INT4 packing and drift rollback keeps edge models steady.',
    fundamentalLimit: 'sample_support',
    disproofTest:
      'If a frozen small-label model matched adapted INT4 models under heavy shift, unlabeled adaptation would not drive the recovery.',
    conceptId: 'edge',
    svgLabel: 'Ten labeled examples adapted via INT4 compression behind a drift rollback gate.',
    pillarId: 'pillar-07',
  },
  shield: {
    id: 'shield',
    eyebrow: 'Sightline Shield · Prompt-Injection Firewall',
    whyQuestion: 'Why can hidden text painted inside an image hijack a vision reader?',
    plainAnswer:
      'Unsigned pixels mix trusted data with hidden commands, breaking a boundary_constraint limit. Quarantining overlays and checking C2PA hashes blocks tampering first.',
    fundamentalLimit: 'boundary_constraint',
    disproofTest:
      'If a raw reader ignored hidden overlays and caught single-byte edits without quarantine or hashes, boundary enforcement would be unneeded.',
    conceptId: 'shield',
    svgLabel: 'Hidden prompt overlay in an image isolated into a quarantine box with C2PA hash verification.',
    pillarId: 'pillar-08',
  },
  atlas: {
    id: 'atlas',
    eyebrow: 'Sightline Atlas · Multi-Band Instruments',
    whyQuestion: 'Why do satellite color photos go blind under clouds while radar still maps ground?',
    plainAnswer:
      'Visible light stops at clouds, hitting a physical boundary_constraint limit. Radar and multi-band sensors pierce weather and lock onto one aligned grid.',
    fundamentalLimit: 'boundary_constraint',
    disproofTest:
      'If ordinary cloud-blocked color photos matched calibrated radar bands on ground change detection, physical band choice would not matter.',
    conceptId: 'atlas',
    svgLabel: 'Clouds blocking RGB light while radar bands penetrate and align on a registration grid.',
    pillarId: 'pillar-08',
  },
  flywheel: {
    id: 'flywheel',
    eyebrow: 'Sightline Flywheel · Merkle Lineage Chain',
    whyQuestion: 'Why does changing one early image break trust across every downstream step?',
    plainAnswer:
      'Unlinked logs hide silent edits, violating a boundary_constraint limit. Hashing each step into its child exposes any upstream tamper immediately.',
    fundamentalLimit: 'boundary_constraint',
    disproofTest:
      'If an unsigned pipeline caught silent upstream payload edits without parent SHA links, cryptographic chaining would be unnecessary.',
    conceptId: 'flywheel',
    svgLabel: 'Four Merkle-linked stages where editing block B3 visibly breaks downstream block B4.',
    pillarId: 'pillar-08',
  },
  agentic: {
    id: 'agentic',
    eyebrow: 'Sightline Agentic · ADR-005 Procedure Search',
    whyQuestion: 'Why does one fixed vision pipeline fail on glass glare while a surveyor adapts?',
    plainAnswer:
      'Fixed pipelines keep flawed cues when scenes break assumptions, hitting an information limit. Inspecting residuals lets sandboxed code switch cues and re-shoot.',
    fundamentalLimit: 'information',
    disproofTest:
      'If one fixed program or static model picker matched per-sample search on reflection scenes, adaptive procedure search would not explain the gain.',
    conceptId: 'agentic',
    svgLabel: 'Fixed ray fooled by glass reflection compared against two-corner re-shoot with residual check.',
    pillarId: 'pillar-09',
  },
};
