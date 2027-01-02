"""Film Grain Size tool plugin (controls organic grain clump size in grain.py)."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    # Consumed together with `grain` inside edit_pipeline for single-pass synthesis.
    return rgb


TOOL = ToolSpec(
    key="grain_size",
    label="Grain Size",
    category="film",
    group="style",
    order=73,
    min_val=1.0,
    max_val=100.0,
    step=1.0,
    default=25.0,
    active_eps=0.5,
    ai_hint="1-100, fine ISO 400 grain (low) to coarse 3200 film clumps (high)",
    is_active=lambda v: abs(float(v) - 25.0) >= 0.5,
    apply=apply,
    subtitle='Adjusts film grain coarseness',
    tip='Controls the spatial clump size of Grain from fine ISO 400 speckles to coarse ISO 3200 chunks; tweak alongside Grain amount.',
    region='whole frame',
    sample_preset={'value': 48},
)
