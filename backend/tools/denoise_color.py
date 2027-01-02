"""Color Denoise plugin using OpenCV fastNlMeansDenoisingColored.

Shares the single-pass NLM helper in denoise_luma.py when both sliders are active.
"""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec
from backend.tools.denoise_luma import apply_denoise_combined


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return apply_denoise_combined(rgb, luma_strength=0.0, color_strength=value)


TOOL = ToolSpec(
    key="denoise_color",
    label="Color Denoise",
    category="detail",
    order=53,
    min_val=0.0,
    max_val=100.0,
    step=1.0,
    ai_hint="0-100, reduces purple/green chroma noise",
    apply=apply,
    subtitle='Removes purple and green blotches',
    tip='Filters chroma noise in YCrCb space without softening sharp edges; raise it on dim high-ISO night and indoor shots.',
    region='colors',
    sample_preset={'value': 45},
)
