"""Wave 1 Vertical Product Pipelines & Pinned CVPR 2026 Research Trace Loader."""

from packages.products.edge import EdgePipeline
from packages.products.reflex import DEFAULT_REFLEX_ASSET_SHA256, ReflexController
from packages.products.research_trace import PINNED_RESEARCH_TRACES, get_research_trace
from packages.products.spatial import SpatialPipeline
from packages.products.studio import StudioPipeline
from packages.products.verify import VerifyPipeline

__all__ = [
    "DEFAULT_REFLEX_ASSET_SHA256",
    "EdgePipeline",
    "PINNED_RESEARCH_TRACES",
    "ReflexController",
    "SpatialPipeline",
    "StudioPipeline",
    "VerifyPipeline",
    "get_research_trace",
]
