"""Selective (Tap-Point U-Point) tool plugin: radial + CIE Lab color similarity."""

from __future__ import annotations

from typing import Any, Iterable

import cv2
import numpy as np

from backend.tools.base import (
    LUMA_B,
    LUMA_G,
    LUMA_R,
    ToolSpec,
    linear_to_srgb,
    smoothstep,
    srgb_to_linear,
)


def apply_selective_pins(
    rgb: np.ndarray, pins: Iterable[dict[str, Any]]
) -> np.ndarray:
    """Apply luminance/color-isolated local edits around user control pins."""
    active_pins = [
        p
        for p in pins
        if p.get("enabled", True)
        and (
            abs(float(p.get("brightness", 0.0))) >= 0.1
            or abs(float(p.get("contrast", 0.0))) >= 0.1
            or abs(float(p.get("saturation", 0.0))) >= 0.1
        )
    ]
    if not active_pins:
        return rgb

    height, width = rgb.shape[:2]
    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)
    lab = cv2.cvtColor(srgb, cv2.COLOR_RGB2Lab)

    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    aspect = width / float(max(1, height))

    out_srgb = srgb.copy()
    for pin in active_pins:
        px = max(0.0, min(1.0, float(pin.get("x", 0.5))))
        py = max(0.0, min(1.0, float(pin.get("y", 0.5))))
        rad = max(0.05, min(0.75, float(pin.get("radius", 25.0)) / 100.0))

        cx = int(round(px * (width - 1)))
        cy = int(round(py * (height - 1)))
        # Robust 5x5 patch sample avoids single noisy pixel bias.
        patch = lab[max(0, cy - 2) : min(height, cy + 3), max(0, cx - 2) : min(width, cx + 3)]
        ref_lab = np.median(patch.reshape(-1, 3), axis=0)

        # Aspect-corrected circular distance in normalized frame space.
        dx = (xx - px) * (aspect if aspect > 1.0 else 1.0)
        dy = (yy - py) * (1.0 / aspect if aspect < 1.0 else 1.0)
        dist = np.sqrt(dx * dx + dy * dy)
        w_spatial = np.power(smoothstep(rad, 0.0, dist), 1.4)

        # Perceptual CIE Lab Delta-E color/luminance similarity mask.
        delta_e = np.linalg.norm(lab - ref_lab[None, None, :], axis=2)
        w_color = np.exp(-np.square(delta_e / 24.0))
        alpha = np.clip(w_spatial * w_color, 0.0, 1.0)[:, :, None]

        if float(alpha.max()) < 1e-4:
            continue

        edited = out_srgb
        br = max(-100.0, min(100.0, float(pin.get("brightness", 0.0)))) / 100.0
        co = max(-100.0, min(100.0, float(pin.get("contrast", 0.0)))) / 100.0
        sa = max(-100.0, min(100.0, float(pin.get("saturation", 0.0)))) / 100.0

        if abs(br) >= 1e-3:
            edited = np.clip(edited + br * 0.42 * (1.0 - 0.35 * np.abs(2.0 * edited - 1.0)), 0.0, 1.0)
        if abs(co) >= 1e-3:
            sc = edited * edited * (3.0 - 2.0 * edited)
            edited = np.clip(edited + co * 0.45 * (sc - edited), 0.0, 1.0)
        if abs(sa) >= 1e-3:
            luma = (LUMA_R * edited[:, :, 0] + LUMA_G * edited[:, :, 1] + LUMA_B * edited[:, :, 2])[:, :, None]
            edited = np.clip(luma + (edited - luma) * (1.0 + sa), 0.0, 1.0)

        out_srgb = out_srgb * (1.0 - alpha) + edited * alpha

    return np.ascontiguousarray(srgb_to_linear(np.clip(out_srgb, 0.0, 1.0)) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    if isinstance(value, list):
        return apply_selective_pins(rgb, value)
    return rgb


TOOL = ToolSpec(
    key="selective",
    label="Selective",
    category="fix",
    group="fix",
    order=66.5,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Edits tapped color spots',
    tip='Drops U-Point pins combining radial distance with CIE Lab color similarity; use it to brighten or recolor one matching object locally.',
    region='colors (local pin)',
    sample_preset=None,
)
