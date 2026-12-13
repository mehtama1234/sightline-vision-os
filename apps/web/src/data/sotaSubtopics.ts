export type SotaPillarId =
  | 'pillar-01'
  | 'pillar-02'
  | 'pillar-03'
  | 'pillar-04'
  | 'pillar-05'
  | 'pillar-06'
  | 'pillar-07'
  | 'pillar-08'
  | 'pillar-09';

export interface SotaSubtopicEntry {
  id: string;
  subtopic: string;
  researchProblem: string;
  solutionApproaches: string;
  failureBoundary: string;
  sourceRef?: string;
}

export const SOTA_SUBTOPICS_BY_PILLAR: Record<SotaPillarId, SotaSubtopicEntry[]> = {
  'pillar-01': [
    {
      id: 'p01-01',
      subtopic: 'Promptable Pixel Masks & Part Outlines',
      researchProblem:
        'Bounding boxes miss exact object silhouettes when items touch, overlap, or hide behind clutter in a flat frame.',
      solutionApproaches:
        'SAM 2 streaming memory + DINOv2/DINOv3 dense self-supervised features for point, box, and text-prompted pixel masks.',
      failureBoundary:
        'Masks bleed across boundaries when foreground and background share identical texture under motion blur.',
      sourceRef: 'perceive-sub-01 (47 papers)',
    },
    {
      id: 'p01-02',
      subtopic: 'Open-Vocabulary & Dense Crowded Detection',
      researchProblem:
        'Closed-list detectors cannot name unseen object classes and drop tiny, rotated, or half-blocked items in dense scenes.',
      solutionApproaches:
        'Grounding DINO + Florence-2 + SigLIP 2 text-region matching paired with YOLO11 / RT-DETR for sub-10 ms edge localization.',
      failureBoundary:
        'Text-region scores drift on domain-specific jargon absent from web caption pairs.',
      sourceRef: 'perceive-sub-02, perceive-sub-05 (74 papers)',
    },
    {
      id: 'p01-03',
      subtopic: 'Perception Under Weather, Night & Sensor Shift',
      researchProblem:
        'Detectors trained on clean daytime photos drop sharply on fog, night glare, fisheye distortion, or new scanner optics.',
      solutionApproaches:
        'Frozen DINOv2/DINOv3 backbones + unsupervised domain alignment and style-invariant feature normalization.',
      failureBoundary:
        'Fails when fog or lens saturation erases edge contrast before pixels reach the encoder.',
      sourceRef: 'perceive-sub-03 (66 papers)',
    },
    {
      id: 'p01-04',
      subtopic: 'Unknown-Class Rejection & Anomaly Spotting',
      researchProblem:
        'Standard classifiers force every unfamiliar defect or out-of-set object into a known label with false confidence.',
      solutionApproaches:
        'Open-set energy scoring + DINOv2 patch-distance anomaly maps + calibrated abstention thresholds.',
      failureBoundary:
        'Near-in-distribution defects that mimic normal texture still pass distance thresholds.',
      sourceRef: 'perceive-sub-04 (48 papers)',
    },
    {
      id: 'p01-05',
      subtopic: 'Specialist Imagery: Gigapixel Slides, X-Rays & Documents',
      researchProblem:
        'Natural-photo recipes fail on billion-pixel pathology slides, monochrome X-rays, dense tables, and scanned equations.',
      solutionApproaches:
        'Docling / Marker / PaddleOCR layout parsers + tiled multi-scale vision encoders trained on domain corpora.',
      failureBoundary:
        'Small-font tables and rare handwritten symbols break when page downsampling drops below glyph stroke width.',
      sourceRef: 'perceive-sub-06 (41 papers)',
    },
  ],

  'pillar-02': [
    {
      id: 'p02-01',
      subtopic: 'Feed-Forward Multi-View 3D Reconstruction',
      researchProblem:
        'Classical Structure-from-Motion fails on textureless walls and takes minutes of iterative matching and bundle adjustment.',
      solutionApproaches:
        'Meta/Oxford VGGT single-pass transformer predicting camera poses, depth maps, point clouds, and tracks in under one second.',
      failureBoundary:
        'Global drift accumulates across long image loops without metric bundle adjustment or loop closure.',
      sourceRef: 'threed-sub-01, threed-sub-09 (147 papers)',
    },
    {
      id: 'p02-02',
      subtopic: 'Real-Time 3D Gaussian Splatting & Neural Sim',
      researchProblem:
        'Volumetric ray-marching neural fields require dozens of sample queries per pixel, blocking interactive fly-through rendering.',
      solutionApproaches:
        'gsplat / Nerfstudio CUDA rasterizers + NVIDIA Omniverse NuRec converting sensor logs into interactive 3DGS worlds.',
      failureBoundary:
        'Novel viewpoints far outside the captured camera baseline expose floaters and unmodeled holes.',
      sourceRef: 'threed-sub-02 (176 papers)',
    },
    {
      id: 'p02-03',
      subtopic: 'Monocular Metric Depth & Stereo Disparity',
      researchProblem:
        'A single flat photo conflates object size with camera distance, leaving absolute metric scale ambiguous.',
      solutionApproaches:
        'Apple Depth Pro sharp zero-shot metric depth + calibrated two-view stereo triangulation with focal-length estimation.',
      failureBoundary:
        'Arbitrary focal-length crops or featureless mirrors break single-view scale estimates without parallax.',
      sourceRef: 'threed-sub-03 (71 papers)',
    },
    {
      id: 'p02-04',
      subtopic: 'Dynamic 4D Scenes & Articulated Human Avatars',
      researchProblem:
        'Static multi-view solvers turn moving cars, flapping cloth, and self-occluding hands into ghosted geometry.',
      solutionApproaches:
        'Deformable 4D Gaussian Splatting + parametric body/hand/face priors + on-device VisionOS/Quest SLAM runtimes.',
      failureBoundary:
        'Fast non-rigid motion captured by a single monocular camera leaves unseen back-side deformations unconstrained.',
      sourceRef: 'threed-sub-04, threed-sub-06 (257 papers)',
    },
    {
      id: 'p02-05',
      subtopic: 'Image-to-3D Asset Synthesis & Language-Grounded 3D',
      researchProblem:
        'Generating watertight textured meshes from one view and attaching open-vocabulary semantics for driving or robots requires inventing unseen backs.',
      solutionApproaches:
        'Hunyuan3D 2.0 + Microsoft TRELLIS PBR mesh generators + 3D semantic occupancy fields grounded to language.',
      failureBoundary:
        'Single-view 3D generators produce thin or non-manifold back faces when silhouettes are symmetric or heavily occluded.',
      sourceRef: 'threed-sub-05, threed-sub-07, threed-sub-08 (472 papers)',
    },
    {
      id: 'p02-06',
      subtopic: 'Online Causal 3DGS & Persistent Stream Memory',
      researchProblem:
        'Offline multi-view 3DGS waits for the full capture before rendering, while naive online chunking suffers pose mismatch and unbounded attention memory past 100 frames.',
      solutionApproaches:
        'ReCoSplat (arXiv:2603.09968) causal 4-8 view chunks with Render-and-Compare (RGB + 9 feature channels) and hybrid KV-cache compression (>90% cut, 45.1 FPS, <12 GiB at 600 views), paired with RetroSplat retroactive map revision and ReMemSplat persistent stream memory.',
      failureBoundary:
        'Render-and-Compare corrects local placement mismatch rather than global pose estimation, so severe camera drift in append-only maps requires Invariant 4 gating and retroactive revision.',
      sourceRef: 'ADR-006 · arXiv:2603.09968 + RetroSplat + ReMemSplat',
    },
  ],

  'pillar-03': [
    {
      id: 'p03-01',
      subtopic: 'Sparse Space-Time Attention & Video Compression',
      researchProblem:
        'All-to-all attention across video frames grows quadratically with clip length, saturating chip memory and bandwidth.',
      solutionApproaches:
        'Hybrid global-anchor sparse attention + 3D causal video VAEs + quantized Wan2.1 / HunyuanVideo DiTs.',
      failureBoundary:
        'Fine high-frequency text and fast small-object trajectories blur when temporal compression ratios exceed motion speed.',
      sourceRef: 'video-sub-02 (100 papers)',
    },
    {
      id: 'p03-02',
      subtopic: 'Physics-Aware Video & Latent World Models',
      researchProblem:
        'Pixel-level video generators learn surface appearance without force, collision, or object permanence laws.',
      solutionApproaches:
        'NVIDIA Cosmos world foundation models + Meta V-JEPA 2 latent predictive models + DeepMind Genie 2/3 interactive rollouts.',
      failureBoundary:
        'Multi-step rollouts accumulate contact drift and object disappearance past short planning horizons.',
      sourceRef: 'video-sub-05 (83 papers)',
    },
    {
      id: 'p03-03',
      subtopic: 'Prompt-Steered Video Generation, Editing & Audio Sync',
      researchProblem:
        'Editing or generating clips with matching sound often breaks camera path, character identity, or lip/impact timing across shots.',
      solutionApproaches:
        'Veo synchronized audio-video + Sora / Kling / Runway Gen-4 camera-path and motion-brush controls + mask-consistent editing.',
      failureBoundary:
        'Complex multi-character occlusions still cause identity swaps and off-beat sound effects across scene cuts.',
      sourceRef: 'video-sub-03, video-sub-04, video-sub-08 (187 papers)',
    },
    {
      id: 'p03-04',
      subtopic: 'Long-Horizon Temporal Reasoning & Pixel Tracking',
      researchProblem:
        'Single-frame glance models miss event order, cause-and-effect, and persistent point identity through camera shake and occlusion.',
      solutionApproaches:
        'Dense point-tracking memory (CoTracker / SAM 2 video memory) + hierarchical temporal event graphs for video QA.',
      failureBoundary:
        'Long complete occlusions followed by sudden viewpoint jumps break point re-identification.',
      sourceRef: 'video-sub-01, video-sub-07 (220 papers)',
    },
    {
      id: 'p03-05',
      subtopic: 'Human Motion Modeling & Video Faithfulness Benchmarks',
      researchProblem:
        'Generated human bodies exhibit foot-sliding and impossible joint angles that standard visual quality scores fail to penalize.',
      solutionApproaches:
        'Kinematic skeleton-constrained motion diffusion + physics-violation and temporal-consistency benchmark suites.',
      failureBoundary:
        'Contact-rich two-person interactions still interpenetrate when ground-contact physics is only softly penalized.',
      sourceRef: 'video-sub-06, video-sub-09 (136 papers)',
    },
  ],

  'pillar-04': [
    {
      id: 'p04-01',
      subtopic: 'Pixel-Grounded Claims & Hallucination Suppression',
      researchProblem:
        'Next-token language priors override image pixels, causing fluent answers that invent absent objects or wrong counts.',
      solutionApproaches:
        'Qwen2.5-VL / Qwen3-VL coordinate-pinned citations + counterfactual region-mask swap verification + contrastive visual decoding.',
      failureBoundary:
        'Tiny or heavily shadowed targets smaller than one patch token still trigger language-prior guesses.',
      sourceRef: 'vlm-sub-01, vlm-sub-02 (115 papers)',
    },
    {
      id: 'p04-02',
      subtopic: 'Verifiable-Reward Visual Reasoning & Thinking-with-Images',
      researchProblem:
        'Text-only chain-of-thought drifts off the image on geometry, counting, and chart problems without inspecting intermediate crops.',
      solutionApproaches:
        'OpenAI o3 Thinking-with-Images (crop/zoom/transform loop) + GRPO reinforcement learning with programmatic IoU, count, and math verifiers.',
      failureBoundary:
        'Tasks lacking a deterministic verifier (such as open-ended clinical judgment) cannot use pure outcome-reward RL.',
      sourceRef: 'vlm-sub-03, vlm-sub-04 (93 papers)',
    },
    {
      id: 'p04-03',
      subtopic: 'Visual Token Pruning & Low-Latency Serving',
      researchProblem:
        'High-resolution documents and multi-image inputs expand into thousands of visual tokens, stalling time-to-first-token.',
      solutionApproaches:
        'Apple FastVLM hybrid encoders + dynamic-resolution token merging + vLLM / SGLang prefix caching and FP8 serving.',
      failureBoundary:
        'Aggressive token pruning drops small dense numbers in financial tables and dense schematics.',
      sourceRef: 'vlm-sub-05, vlm-sub-07 (141 papers)',
    },
    {
      id: 'p04-04',
      subtopic: 'GUI Computer-Use Agents, Documents & Multimodal RAG',
      researchProblem:
        'Operating live screens and answering over private chart/table archives fails when models lack DOM trees or external retrieval.',
      solutionApproaches:
        'Anthropic Computer Use / ByteDance UI-TARS pixel-level GUI grounding + Gemini 2.5 spatial pointing + multimodal RAG retrieval.',
      failureBoundary:
        'Dynamic popups, tiny unlabeled icons, and multi-step state rollbacks cause cascading misclicks.',
      sourceRef: 'vlm-sub-06, vlm-sub-08, vlm-sub-11 (92 papers)',
    },
    {
      id: 'p04-05',
      subtopic: 'Spatial Reasoning, Specialist VLMs & Safety Audits',
      researchProblem:
        'General internet VLMs misjudge left/right 3D relations, miss medical/industrial cues, and obey hidden typographic prompt injections.',
      solutionApproaches:
        '3D-aware spatial pointing + specialist medical/industrial fine-tuning + adversarial red-team benchmarks and instruction-isolation guards.',
      failureBoundary:
        'Unseen adversarial pixel overlays can still hijack tool calls unless untrusted image text is quarantined outside system prompts.',
      sourceRef: 'vlm-sub-10, vlm-sub-12, vlm-sub-13, vlm-sub-14 (146 papers)',
    },
  ],

  'pillar-05': [
    {
      id: 'p05-01',
      subtopic: 'Few-Step Rectified Flow & Generative Engine Redesign',
      researchProblem:
        'Curved multi-step denoising forces 30–50 full memory-bound weight passes per image, stalling interactive creation.',
      solutionApproaches:
        'Black Forest Labs FLUX rectified-flow MMDiT + 4-step trajectory distillation and consistency samplers.',
      failureBoundary:
        'Extreme out-of-distribution compositions lose fine micro-texture when pushed down to 1–2 steps.',
      sourceRef: 'generation-sub-01, generation-sub-02 (173 papers)',
    },
    {
      id: 'p05-02',
      subtopic: 'Instruction-Based Editing & Identity-Locked Steering',
      researchProblem:
        'Text prompts alone cannot preserve a specific face, logo, layout, or lighting while editing only one chosen region.',
      solutionApproaches:
        'Native multi-turn image editing + ByteDance Seedream / OmniControl + ComfyUI ControlNet, IP-Adapter, and attention surgery.',
      failureBoundary:
        'Large pose or lighting edits leak identity drift into unmasked background regions.',
      sourceRef: 'generation-sub-04, generation-sub-05 (134 papers)',
    },
    {
      id: 'p05-03',
      subtopic: 'Preference Alignment & Plan-Before-Draw Composition',
      researchProblem:
        'Likelihood-trained generators miscount objects, ignore spatial prepositions, and produce extra limbs under multi-constraint prompts.',
      solutionApproaches:
        'Disentangled human-preference reward modeling + ThinkGen layout/reasoning pre-planning before pixel synthesis.',
      failureBoundary:
        'Reward over-optimization narrows visual diversity and produces overly glossy, uniform lighting.',
      sourceRef: 'generation-sub-03, generation-sub-06 (96 papers)',
    },
    {
      id: 'p05-04',
      subtopic: 'Real-Photo Restoration & Synthetic Data Factories',
      researchProblem:
        'Blur, haze, low light, and scarce labeled edge cases degrade real vision pipelines, while naive synthetic data introduces domain bias.',
      solutionApproaches:
        'Burst/diffusion restoration (VOSR / TUDSR) + controllable synthetic data generation filtered by geometry and label consistency.',
      failureBoundary:
        'Generative restoration hallucinates plausible-looking text or faces that disagree with the true degraded scene.',
      sourceRef: 'generation-sub-07, generation-sub-08 (140 papers)',
    },
    {
      id: 'p05-05',
      subtopic: 'Licensed Corpora, Watermarks & Output Safety Grading',
      researchProblem:
        'Open generators expose studios to copyright infringement, jailbreaks, impersonation, and unverified visual claims.',
      solutionApproaches:
        'Adobe Firefly licensed-corpus training + C2PA Content Credentials + diffusion-native watermarking and automated safety grading.',
      failureBoundary:
        'Heavy cropping, re-encoding, or analog screen-capture weakens fragile pixel watermarks.',
      sourceRef: 'generation-sub-09 (43 papers)',
    },
  ],

  'pillar-06': [
    {
      id: 'p06-01',
      subtopic: 'Dual-System Vision-Language-Action (VLA) Control',
      researchProblem:
        'Running a large VLM directly inside a motor control loop injects 200–400 ms phase lag, turning small bumps into unstable oscillations.',
      solutionApproaches:
        'NVIDIA Isaac GR00T N1 + Physical Intelligence pi0 / pi0.5 pairing a slow System-2 VLM planner with a 50 Hz (<= 20 ms) flow/diffusion action expert and SAFE_HOLD interlock.',
      failureBoundary:
        'Sudden unmodeled contact or slip during a System-2 replan still requires hardware-level torque limits to prevent damage.',
      sourceRef: 'embodied-sub-01, vlm-sub-09 (51 papers)',
    },
    {
      id: 'p06-02',
      subtopic: 'Dexterous Grasping & Contact-Rich Manipulation',
      researchProblem:
        'Multi-fingered hands must pick grasp points, approach angles, and contact forces on unfamiliar deformable objects under self-occlusion.',
      solutionApproaches:
        'Google DeepMind Gemini Robotics 3D affordance grounding + proprioceptive-privileged contrastive policies + wrist-camera feedback.',
      failureBoundary:
        'Transparent, reflective, or tightly packed objects corrupt visual depth and cause missed finger contacts.',
      sourceRef: 'embodied-sub-02 (10 papers)',
    },
    {
      id: 'p06-03',
      subtopic: 'End-to-End Autonomous Driving Policies',
      researchProblem:
        'Mapping raw multi-camera streams straight to steering trajectories breaks on rare long-tail hazards absent from routine driving logs.',
      solutionApproaches:
        'Waymo EMMA multimodal driving foundation + planning-oriented active learning (ActiveAD) + safety-checked trajectory envelopes.',
      failureBoundary:
        'Unseen road-worker gestures or erratic multi-agent cut-ins fall outside training trajectory distributions.',
      sourceRef: 'embodied-sub-03 (17 papers)',
    },
    {
      id: 'p06-04',
      subtopic: 'Long-Horizon Screen & Software Execution Agents',
      researchProblem:
        'Multi-step desktop, mobile, and game workflows accumulate compounding errors when an early UI misclick alters downstream state.',
      solutionApproaches:
        'Execution-feedback RL schedulers + hierarchical subgoal memory + visual state verification after each action.',
      failureBoundary:
        'Non-deterministic network latency or irreversible destructive clicks fail without explicit confirmation gates.',
      sourceRef: 'embodied-sub-04 (14 papers)',
    },
    {
      id: 'p06-05',
      subtopic: 'Internal World Models for Offline Policy Practice',
      researchProblem:
        'Real-robot trial-and-error is slow and physically hazardous, limiting coverage of recovery trajectories.',
      solutionApproaches:
        'Action-conditioned latent world models + Isaac Sim / Cosmos synthetic rollouts for safe pre-deployment policy practice.',
      failureBoundary:
        'Sim-to-real friction and compliance gaps transfer poorly when simulated contact dynamics diverge from real hardware.',
      sourceRef: 'embodied-sub-05 (14 papers)',
    },
  ],

  'pillar-07': [
    {
      id: 'p07-01',
      subtopic: 'Online Test-Time Adaptation (TTA) & Drift Rollback',
      researchProblem:
        'Field cameras face shifting weather, lighting, and sensor wear with zero fresh human labels, causing silent accuracy decay.',
      solutionApproaches:
        'Online entropy-minimizing TTA + self-supervised batch statistics alignment + automatic checkpoint rollback when confidence collapses.',
      failureBoundary:
        'Continuous TTA under severely corrupted streams can overfit to noise and collapse if rollback gates are disabled.',
      sourceRef: 'learning-sub-03 (24 papers)',
    },
    {
      id: 'p07-02',
      subtopic: 'INT4 / FP4 Quantization & Edge NPU Compilation',
      researchProblem:
        'Frontier vision and VLM weights exceed mobile and camera RAM, power, and thermal budgets in FP16/FP32.',
      solutionApproaches:
        'NVIDIA TensorRT Model Optimizer (FP8/NVFP4) + Apple Core ML / Qualcomm AI Hub INT4/INT8 compilation + NuWa class-specific pruning.',
      failureBoundary:
        'Activation outliers in small vision backbones cause sharp accuracy drops under naive INT4 quantization without calibration data.',
      sourceRef: 'learning-sub-02 (28 papers)',
    },
    {
      id: 'p07-03',
      subtopic: 'Continual Learning Without Catastrophic Forgetting',
      researchProblem:
        'Updating shared network weights on new tasks overwrites earlier visual classes because gradient descent has no memory lock.',
      solutionApproaches:
        'Replay-free weight-importance protection + knowledge-overflow retrodiction + modular LoRA adapter routing.',
      failureBoundary:
        'Long sequences of shifting domains still exhaust fixed adapter capacity or blur overlapping class boundaries.',
      sourceRef: 'learning-sub-01 (21 papers)',
    },
    {
      id: 'p07-04',
      subtopic: 'Federated, Few-Shot & Synthetic Auto-Curation Flywheels',
      researchProblem:
        'Medical, industrial, and personal datasets cannot be pooled centrally and offer only a handful of labeled corner cases.',
      solutionApproaches:
        'ProxyFL federated semi-supervised learning + Fed-ADE shift adaptation + Cosmos/Nemotron synthetic data auto-curation.',
      failureBoundary:
        'Non-IID hospital or site skew causes federated updates to diverge when local label distributions barely overlap.',
      sourceRef: 'learning-sub-05 (27 papers)',
    },
    {
      id: 'p07-05',
      subtopic: 'Adversarial Defense, Noisy Labels & Mechanistic Attribution',
      researchProblem:
        'Tiny adversarial perturbations, mislabeled training sets, and spurious shortcut heads silently flip model predictions.',
      solutionApproaches:
        'Unbiased subnetwork discovery + CIGMA causal attention-head attribution + noise-tolerant loss regularization.',
      failureBoundary:
        'Adaptive white-box attacks crafted against the specific defense still bypass static input filters.',
      sourceRef: 'learning-sub-04 (17 papers)',
    },
  ],

  'pillar-08': [
    {
      id: 'p08-01',
      subtopic: 'Neuromorphic Event Cameras & Microsecond Sensing',
      researchProblem:
        'Fixed-clock 30 fps RGB cameras waste bandwidth on static backgrounds and blur fast-moving objects between shutters.',
      solutionApproaches:
        'Prophesee / Sony asynchronous event sensors + spiking neural tracking (SDTrack) + mixed-spike 240 FPS stereo vision.',
      failureBoundary:
        'Completely static scenes with zero camera or object motion emit no brightness-change events.',
      sourceRef: 'emerging-sub-01 (69 papers)',
    },
    {
      id: 'p08-02',
      subtopic: 'All-Weather Radar, LiDAR, SAR & Non-Line-of-Sight Physics',
      researchProblem:
        'Visible-light cameras go blind in heavy fog, smoke, darkness, and around corners where optical rays scatter or block.',
      solutionApproaches:
        'Millimeter-wave radar + LiDAR + polarization and multi-detector physics fusion (including SEM surface reconstruction).',
      failureBoundary:
        'Multipath radar reflections off wet metal surfaces create ghost returns unless cross-checked with geometry priors.',
      sourceRef: 'emerging-sub-03 (71 papers)',
    },
    {
      id: 'p08-03',
      subtopic: 'Earth Observation & Scientific Instrument Vision',
      researchProblem:
        'Continuous satellite passes, microscopes, cryo-EM, and brain scans arrive in non-RGB bands and gigapixel scales with scarce labels.',
      solutionApproaches:
        'Clay / Prithvi / AlphaEarth multispectral-SAR foundation models + MedGemma / Virchow / UNI pathology encoders + fMRI-to-image decoding.',
      failureBoundary:
        'Cross-sensor calibration drift and rare atmospheric or staining artifacts break zero-shot transfer across instruments.',
      sourceRef: 'emerging-sub-02, emerging-sub-04, emerging-sub-05 (166 papers)',
    },
    {
      id: 'p08-04',
      subtopic: 'Cryptographic Provenance (C2PA) & Deepfake Detection',
      researchProblem:
        'Synthetic media now fools human eyes, while stripping metadata or re-compressing files erases fragile authenticity cues.',
      solutionApproaches:
        'C2PA signed manifests + SynthID / MaxMark invertible latent watermarks + retrieval-based generator attribution.',
      failureBoundary:
        'Unsigned screenshots, analog re-photography, and unseen generator architectures defeat metadata-only and detector-only checks.',
      sourceRef: 'emerging-sub-06, emerging-sub-07 (94 papers)',
    },
    {
      id: 'p08-05',
      subtopic: 'Machine Unlearning, Privacy & Multimodal Safety Shields',
      researchProblem:
        'Consent and law require erasing specific faces or concepts from trained weights without full retraining, while defending against jailbreaks.',
      solutionApproaches:
        'Targeted concept unlearning + DeepProtect proactive face-swap defense + MLCommons multimodal prompt-injection quarantine suites.',
      failureBoundary:
        'Unlearned concepts can resurface under adversarial re-prompting or downstream LoRA fine-tuning.',
      sourceRef: 'emerging-sub-08 (38 papers)',
    },
  ],

  'pillar-09': [
    {
      id: 'p09-01',
      subtopic: 'Per-Sample Program Search for 3D Geometric Perception',
      researchProblem:
        'Fixed perception pipelines and static expert routers fail when glass reflections or occlusions violate built-in scene priors.',
      solutionApproaches:
        'Agentic Geometric Perception (arXiv:2612.06322) + SpatialClaw (arXiv:2606.13673) stateful Python kernel composing SAM3, Depth-Anything 3, and math checks.',
      failureBoundary:
        'On uncalibrated single-view metric depth or intrinsics, a geometrically regular program can still lock onto the wrong absolute scale without a second view.',
      sourceRef: 'Survey 09 Domain 1 (arXiv:2612.06322, 2606.13673, 46 CVPR papers)',
    },
    {
      id: 'p09-02',
      subtopic: 'Procedural CAD, CSG & Video-as-Code Synthesis',
      researchProblem:
        'Direct mesh and video generators produce non-manifold geometry, broken mechanical mates, and uneditable pixel soup.',
      solutionApproaches:
        'Procedura (arXiv:2608.26238) + DuetCrafter (arXiv:2612.06105) + aDSL / Video-Coder writing typed CSG and scene programs verified by compiler and render loops.',
      failureBoundary:
        'Organic, sculpted, or highly irregular freeform shapes resist concise parametric CSG programs.',
      sourceRef: 'Survey 09 Domain 2 (arXiv:2608.26238, 2612.06105, 2608.17975)',
    },
    {
      id: 'p09-03',
      subtopic: 'Offline Agentic Hill Climbing Distilled to Real-Time VLA',
      researchProblem:
        'Multi-turn coding agents take seconds to minutes—far too slow for 50 Hz robot reflexes—yet static policies repeat edge-case failures.',
      solutionApproaches:
        'Agentic Hill Climbing (arXiv:2612.05579) + Harness Design (arXiv:2611.34778) searching local sim fixes (prefix-edit-resume) and distilling into pi0.5 / Fast-WAM.',
      failureBoundary:
        'Fixes discovered in simulation fail on hardware if the simulator misses cable tension, friction, or sensor noise.',
      sourceRef: 'Survey 09 Domain 3 (arXiv:2612.05579, 2611.39572, 2611.34778)',
    },
    {
      id: 'p09-04',
      subtopic: 'Active Frame Selection & Turn-Scaled Omni-Modal Search',
      researchProblem:
        'Feeding every frame of a long audio-visual stream into a giant VLM wastes compute on redundant seconds while missing brief cues.',
      solutionApproaches:
        'OmniAgent (ICML 2026) + AMUSE (arXiv:2512.16250) actively selecting key audio-visual moments and scaling inspection turns at test time.',
      failureBoundary:
        'If the initial coarse scan misses a brief visual clue, later zoom turns cannot recover the skipped timestamp.',
      sourceRef: 'Survey 09 Domain 4 (OmniAgent ICML 2026, arXiv:2512.16250)',
    },
    {
      id: 'p09-05',
      subtopic: 'Evolutionary Retrieval Programs & Test-Time Harness Evolution',
      researchProblem:
        'Frozen embedding APIs and fixed LLM control harnesses plateau on new domains where retraining weights is impossible or too costly.',
      solutionApproaches:
        'Test-Time Compute for Dense Retrieval (arXiv:2605.11374) evolutionary Python scoring + TTHE (arXiv:2607.08124) evolving the executable harness without weight updates.',
      failureBoundary:
        'Without a reliable execution-grounded feedback signal, harness evolution overfits to noisy proxy heuristics.',
      sourceRef: 'Survey 09 Domains 5 & 6 (arXiv:2605.11374, 2607.08124)',
    },
  ],
};
