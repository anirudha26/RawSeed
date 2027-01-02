"""Exposure (linear EV stops) tool plugin."""

from __future__ import annotations

import numpy as np

from backend.tools.base import ToolSpec


def apply(rgb: np.ndarray, value: float) -> np.ndarray:
    return rgb * float(2.0 ** value)


TOOL = ToolSpec(
    key="exposure",
    label="Exposure",
    category="light",
    order=20,
    min_val=-4.0,
    max_val=4.0,
    step=0.05,
    unit=" EV",
    decimals=2,
    active_eps=1e-3,
    ai_hint="EV stops, overall brightness",
    apply=apply,
    subtitle='Sets overall photo brightness',
    tip='Multiplies linear light in exact EV stops like camera shutter/ISO; use it first to set balanced global brightness.',
    region='whole frame',
    sample_preset={'value': 0.45},
)
