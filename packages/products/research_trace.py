"""Offline pinned CVPR 2026 research trace loader for all 5 Sightline Vision OS products.

All data is embedded verbatim from `knowledge/cvpr-2026/TRACEABILITY-MATRIX.md` and
pinned `mehtama1234/cv-conference-analysis` (commit `8e5fe24`) MML packets so
`GET /v1/research/trace/{product}` works 100% deterministically offline in CI without
requiring sibling repositories to be mounted.
"""

from __future__ import annotations

from packages.core.models import ProductName, ResearchTraceResponse, WhyLadder

PINNED_RESEARCH_TRACES: dict[ProductName, ResearchTraceResponse] = {
    "spatial": ResearchTraceResponse(
        product="spatial",
        pillar="02-threed-geometry-splatting",
        subtheme="feed-forward-3dgs",
        lab_receipt="labs/lab02_threed_geometry_splatting.py",
        lab_metrics_summary="46.8x MAE cut, 49.15x splat speedup (lab02 + lab01)",
        paper_count=1126,
        lab_share_pct=30.1,
        code_rate_pct=25.0,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/deep-surveys/02-threed-geometry-splatting.md",
        source_sha256="4a1112db5a56a38aa8876aad9efd44c862fda67468da40d9655fc675ea49d393",
        inspection_scope="complete_source_read",
        fundamental_limit="information",
        why_ladder=WhyLadder(
            what_changed=(
                "Replaced slow iterative multi-stage geometry pipelines and heavy volume "
                "marching with feed-forward multi-view point predictors and explicit 3D "
                "soft-blob clouds."
            ),
            why_it_helps=(
                "Predicting camera pose and 3D points jointly enforces cross-view agreement "
                "in one pass, while explicit colored blobs render directly onto the screen "
                "without querying a giant network per ray."
            ),
            why_that_matters=(
                "A 2D projection destroys the distance along every camera ray; recovering "
                "metric 3D shape hits a fundamental information limit that only multi-view "
                "geometry and learned 3D priors can resolve."
            ),
            fundamental_limit="information",
            simple_picture=(
                "Imagine looking at a shadow puppet on a wall. From one angle it could be a "
                "giant bird far away or a small hand close to the lamp; stepping two feet "
                "sideways reveals the true 3D hand immediately."
            ),
            disproof_test=(
                "If a single-view predictor without multi-view consistency or geometric "
                "priors achieved equal metric depth accuracy on unseen rooms with reflective "
                "or blank walls, multi-view agreement would not be the binding mechanism."
            ),
        ),
    ),
    "studio": ResearchTraceResponse(
        product="studio",
        pillar="05-generation-controllable-pixels",
        subtheme="rectified-flow-few-step",
        lab_receipt="labs/lab05_generation_controllable_pixels.py",
        lab_metrics_summary="12.5x fewer passes (lab05) + 15.47x video compute cut, 1.8->0.11 GB (lab03)",
        paper_count=588,
        lab_share_pct=40.2,
        code_rate_pct=22.8,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/deep-surveys/05-generation-controllable-pixels.md",
        source_sha256="5a39cdd3f2159602db7e486d543d1c95baa545fbdb23ab8b7a54ca10e597e3a4",
        inspection_scope="complete_source_read",
        fundamental_limit="waiting_or_movement",
        why_ladder=WhyLadder(
            what_changed=(
                "Moved from curved multi-step noise removal with text-only prompts to "
                "straight-path flow matching, step distillation (4-8 steps), and explicit "
                "layout/pose/identity conditioning plus reward alignment."
            ),
            why_it_helps=(
                "Straightening the path from noise to image cuts the sequential steps "
                "required per picture, while feeding explicit pose, mask, or reference "
                "controls constrains pixels directly instead of hoping text prompts steer them."
            ),
            why_that_matters=(
                "Each denoising step requires a full forward pass through a multi-billion-weight "
                "model; cutting 50 sequential passes to 4-8 directly removes a waiting_or_movement "
                "latency bottleneck for interactive editing."
            ),
            fundamental_limit="waiting_or_movement",
            simple_picture=(
                "Imagine walking from a messy room to a tidy room. Instead of wandering in "
                "fifty zig-zag loops while someone shouts vague hints from another room, you "
                "follow four straight steps using a floor plan taped to the wall."
            ),
            disproof_test=(
                "If 4-step straight-path flow matching produced the same slow wall-clock "
                "latency as 50-step sampling—or if text-only prompts matched layout-guided "
                "conditioning on strict multi-object placement—neither straight paths nor "
                "spatial guides would explain the gain."
            ),
        ),
    ),
    "verify": ResearchTraceResponse(
        product="verify",
        pillar="04-vlm-grounded-reasoning",
        subtheme="coordinate-grounded-vlm",
        lab_receipt="labs/lab04_vlm_grounded_reasoning.py",
        lab_metrics_summary="hallucination 28.4% -> 0.4%, exact count 33.2% -> 89.6% (lab04)",
        paper_count=628,
        lab_share_pct=29.7,
        code_rate_pct=26.8,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/deep-surveys/04-vlm-grounded-reasoning.md",
        source_sha256="46b7ff21d4733028e42e3c4e944dcc8f8e8f305661f9adced87a3e3754658ce1",
        inspection_scope="complete_source_read",
        fundamental_limit="incentive_or_proxy_gap",
        why_ladder=WhyLadder(
            what_changed=(
                "Shifted from single-pass caption-style answering to grounded visual "
                "chain-of-thought, region pointing, and tool-assisted zoom/crop loops "
                "trained with verifiable visual rewards."
            ),
            why_it_helps=(
                "Requiring the model to point at bounding regions or crop fine details "
                "before emitting an answer forces predictions to depend on actual image "
                "evidence rather than text priors."
            ),
            why_that_matters=(
                "Training solely on fluent text answers rewards sounding plausible over "
                "checking pixels, creating an incentive_or_proxy_gap where models "
                "hallucinate objects that match the prompt but are absent from the image."
            ),
            fundamental_limit="incentive_or_proxy_gap",
            simple_picture=(
                "Imagine a student answering a question about a wall chart from across the "
                "room by guessing what charts usually say, instead of walking up, putting "
                "a finger on each bar, and counting aloud."
            ),
            disproof_test=(
                "If a model answered counting, chart-reading, and visual-contradiction "
                "questions identically when the input photo was swapped for a blank or "
                "mismatched image, its answers would be driven by text priors rather than "
                "visual grounding."
            ),
        ),
    ),
    "reflex": ResearchTraceResponse(
        product="reflex",
        pillar="06-embodied-vision-action",
        subtheme="dual-system-vla-control",
        lab_receipt="labs/lab06_embodied_vision_action.py",
        lab_metrics_summary="20 ms stable 0.0 error vs. 400 ms overshoot 16.59 (lab06)",
        paper_count=65,
        lab_share_pct=27.8,
        code_rate_pct=24.6,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/deep-surveys/06-embodied-vision-action.md",
        source_sha256="c6faf39434fd4667bc443a3c36a247067463b0e74f7e41b0d272d9e8f86bb1e1",
        inspection_scope="complete_source_read",
        fundamental_limit="feedback_or_delay",
        why_ladder=WhyLadder(
            what_changed=(
                "Replaced open-loop perception-then-script pipelines with dual-system "
                "vision-action policies (slow scene reasoning paired with high-frequency "
                "continuous motion experts) plus closed-loop safety gates."
            ),
            why_it_helps=(
                "Running a fast reflex controller at high frequency corrects physical slips "
                "immediately, while a slower reasoning layer handles high-level goals "
                "without stalling the motor loop."
            ),
            why_that_matters=(
                "Physical actions alter the world continuously; any sensing or compute lag "
                "creates a feedback_or_delay instability where an arm or vehicle acts on "
                "stale state and compounds small errors into crashes."
            ),
            fundamental_limit="feedback_or_delay",
            simple_picture=(
                "Imagine balancing a broomstick on your palm while reading a recipe. Your "
                "hand makes tiny instant balance corrections every split second while your "
                "eyes read the next recipe step at a slower pace."
            ),
            disproof_test=(
                "If running a single slow 2-second reasoning model directly in the motor "
                "loop achieved the same zero-collision, zero-drop rate on moving tasks as a "
                "fast closed-loop controller, control delay would not be the binding limit."
            ),
        ),
    ),
    "edge": ResearchTraceResponse(
        product="edge",
        pillar="08-frontier-sensors-trust",
        subtheme="earth-observation-non-rgb",
        lab_receipt="labs/lab08_frontier_sensors_trust.py",
        lab_metrics_summary="TTA 81.3%->98.7%, INT4 8x smaller (lab07) + 200x sharper event blur & 100% C2PA tamper detect (lab08)",
        paper_count=438,
        lab_share_pct=17.2,
        code_rate_pct=44.9,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/deep-surveys/08-frontier-sensors-trust.md",
        source_sha256="76cfe340984de6e880ed8782d336f5a99d921b53da1a94c7688fb694e9b95022",
        inspection_scope="complete_source_read",
        fundamental_limit="boundary_constraint",
        why_ladder=WhyLadder(
            what_changed=(
                "Built domain-specific sensor encoders (event cameras, radar/SAR, gigapixel "
                "pathology, Earth observation) alongside cryptographic provenance headers "
                "(C2PA), invisible watermarks, and targeted forgetting methods."
            ),
            why_it_helps=(
                "Respecting each sensor's native physics preserves signals that standard "
                "color pipelines discard, while cryptographic provenance verifies media "
                "origin without relying solely on fragile pixel-artifact detectors."
            ),
            why_that_matters=(
                "Scientific instruments, medical regulations, privacy laws (right to be "
                "forgotten), and adversarial attackers impose hard boundary_constraint walls "
                "that generic photo models cannot safely ignore."
            ),
            fundamental_limit="boundary_constraint",
            simple_picture=(
                "Imagine trying to read an X-ray with sunglasses meant for the beach, or "
                "spotting counterfeit bills by eyesight alone instead of checking the woven "
                "security thread built into the paper."
            ),
            disproof_test=(
                "If an off-the-shelf color photo model matched specialized sensor encoders "
                "on radar/pathology/event data—and passive fake detectors caught every "
                "adaptive attack without cryptographic provenance—sensor-native and "
                "provenance designs would be unnecessary."
            ),
        ),
    ),
    "shield": ResearchTraceResponse(
        product="shield",
        pillar="08-frontier-sensors-trust",
        subtheme="learning-sub-04-adversarial-prompt-firewall",
        lab_receipt="labs/lab08_frontier_sensors_trust.py",
        lab_metrics_summary="100% C2PA tamper detection (lab08) + learning-sub-04 (17 papers, 0.0% lab share, 35.3% code)",
        paper_count=17,
        lab_share_pct=0.0,
        code_rate_pct=35.3,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/subtheme_intelligence.json",
        source_sha256="04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902",
        inspection_scope="complete_source_read",
        fundamental_limit="boundary_constraint",
        why_ladder=WhyLadder(
            what_changed=(
                "Added a pre-inference firewall combining JPEG-resampling patch cosine drift, "
                "low-contrast border-strip text detection, and cryptographic C2PA manifest verification "
                "before pixels reach downstream vision-language models."
            ),
            why_it_helps=(
                "Re-encoding pixels through lossy smoothing attenuates high-frequency adversarial "
                "perturbations so feature vectors shift sharply, while border-strip edge scanning "
                "isolates hidden white-on-white instructions before a language decoder can read them."
            ),
            why_that_matters=(
                "Unchecked pixels cross the trust boundary directly into token space, creating a "
                "hard boundary_constraint where imperceptible noise or hidden text hijacks tool calls."
            ),
            fundamental_limit="boundary_constraint",
            simple_picture=(
                "Imagine an airport baggage X-ray and passport UV lamp at the gate: invisible ink "
                "and forged seals are stopped at the checkpoint before anyone boards the plane."
            ),
            disproof_test=(
                "If unscreened multimodal models ignored low-contrast border text and high-frequency "
                "adversarial noise with zero hijacked outputs across adaptive red-team suites, a "
                "pre-inference pixel firewall would not be required."
            ),
        ),
    ),
    "atlas": ResearchTraceResponse(
        product="atlas",
        pillar="08-frontier-sensors-trust",
        subtheme="emerging-sub-05-earth-observation-change",
        lab_receipt="labs/lab08_frontier_sensors_trust.py",
        lab_metrics_summary="emerging-sub-05 (89 papers, 11.1% lab share, 44.9% code) + lab07/lab08 multi-band calibration",
        paper_count=89,
        lab_share_pct=11.1,
        code_rate_pct=44.9,
        source_repo="mehtama1234/cv-conference-analysis",
        source_commit="8e5fe24",
        source_path="research/subtheme_intelligence.json",
        source_sha256="04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902",
        inspection_scope="complete_source_read",
        fundamental_limit="sample_support",
        why_ladder=WhyLadder(
            what_changed=(
                "Paired multi-temporal SAR and optical spectral bands with explicit radiometric "
                "calibration error, cross-band agreement, sub-pixel registration, and cloud-cover gates."
            ),
            why_it_helps=(
                "Checking radiometric drift and radar-optical agreement before emitting change "
                "polygons prevents cloud shadows, sensor gain shifts, or misaligned orbits from "
                "masquerading as real physical deforestation or infrastructure change."
            ),
            why_that_matters=(
                "Scientific and satellite sensors have scarce labeled change ground truth across "
                "weather and seasons, hitting a sample_support limit where uncalibrated bands "
                "produce false change alarms."
            ),
            fundamental_limit="sample_support",
            simple_picture=(
                "Imagine comparing two photos of a garden taken a week apart—one at sunny noon and "
                "one under storm clouds—without matching brightness or aligning the fence posts first."
            ),
            disproof_test=(
                "If raw uncalibrated optical bands with 5-pixel orbit drift and 60% cloud cover "
                "produced identical verified change polygons as calibrated SAR+optical pairs, "
                "radiometric and registration gates would not be necessary."
            ),
        ),
    ),
}


def get_research_trace(product: str) -> ResearchTraceResponse:
    """Return pinned CVPR 2026 research trace for the requested product."""
    key = product.strip().lower()
    if key not in PINNED_RESEARCH_TRACES:
        raise KeyError(
            f"Unknown product {product!r}. Expected one of: {sorted(PINNED_RESEARCH_TRACES)}."
        )
    return PINNED_RESEARCH_TRACES[key]  # type: ignore[index]
