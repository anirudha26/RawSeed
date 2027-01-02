"""Grunge texture plugin: deterministic procedural film scratches, dust & grain."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from backend.tools.base import (
    ToolSpec,
    blend_srgb_mode,
    gaussian_blur_f32,
    linear_to_srgb,
    srgb_to_linear,
)


def _generate_grunge_texture(h: int, w: int, style: int) -> np.ndarray:
    """Build deterministic procedural grayscale overlay texture centered at 0.5."""
    rng = np.random.default_rng(seed=9000 + style * 137)

    # Low-frequency cloudy emulsion/paper variation rendered at small grid for speed & parity.
    gh, gw = max(16, min(240, h // 4)), max(16, min(240, w // 4))
    coarse = rng.standard_normal((gh, gw)).astype(np.float32)
    coarse = gaussian_blur_f32(coarse, 3.0 if style in (1, 3) else 6.0)
    coarse = coarse / max(1e-4, float(coarse.std()))
    tex = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_LINEAR)

    # Scale to ~[0, 1] mid-gray base for soft-light / overlay blending.
    tex = np.clip(0.5 + tex * (0.14 if style != 4 else 0.20), 0.0, 1.0)

    # Deterministic vertical scratches & fine film hairs scaled cleanly to canvas size.
    canvas_u8 = np.full((h, w), 128, dtype=np.uint8)
    n_scratches = {1: 12, 2: 24, 3: 8, 4: 34}.get(style, 14)
    for _ in range(n_scratches):
        x0 = int(rng.integers(0, max(1, w)))
        x1 = int(np.clip(x0 + rng.integers(-max(2, w // 90), max(3, w // 90)), 0, max(0, w - 1)))
        y0 = int(rng.integers(0, max(1, h // 2)))
        y1 = int(np.clip(y0 + rng.integers(h // 4, max(h // 4 + 1, h)), 0, max(0, h - 1)))
        shade = int(rng.choice([45, 70, 200, 225]))
        thick = max(1, int(round(min(h, w) / 900.0)))
        cv2.line(canvas_u8, (x0, y0), (x1, y1), shade, thickness=thick, lineType=cv2.LINE_AA)

    # Subtle dust specks.
    n_dust = {1: 60, 2: 110, 3: 45, 4: 150}.get(style, 70)
    for _ in range(n_dust):
        cx = int(rng.integers(0, max(1, w)))
        cy = int(rng.integers(0, max(1, h)))
        r = max(1, int(round(rng.uniform(0.6, 2.2) * (min(h, w) / 900.0))))
        shade = int(rng.choice([30, 230]))
        cv2.circle(canvas_u8, (cx, cy), r, shade, thickness=-1, lineType=cv2.LINE_AA)

    scratches = (canvas_u8.astype(np.float32) - 128.0) / 255.0
    combined = np.clip(tex + scratches * 0.85, 0.0, 1.0)
    return np.repeat(combined[:, :, None], 3, axis=2)


def apply_grunge(rgb: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Apply procedural grunge texture with brightness, contrast, and strength."""
    if not isinstance(cfg, dict):
        return rgb
    strength = max(0.0, min(100.0, float(cfg.get("texture_strength", 0.0)))) / 100.0
    if strength < 1e-3:
        return rgb
    style = max(1, min(4, int(round(float(cfg.get("style", 1))))))
    bright = max(-50.0, min(50.0, float(cfg.get("brightness", 0.0)))) / 100.0
    contrast = max(-50.0, min(50.0, float(cfg.get("contrast", 0.0)))) / 100.0

    hdr_excess = np.maximum(rgb - 1.0, 0.0)
    srgb = linear_to_srgb(np.clip(rgb, 0.0, 1.0)).astype(np.float32)

    if abs(bright) >= 1e-3:
        srgb = np.clip(srgb + bright * 0.35, 0.0, 1.0)
    if abs(contrast) >= 1e-3:
        srgb = np.clip(0.5 + (srgb - 0.5) * (1.0 + contrast * 0.85), 0.0, 1.0)

    tex = _generate_grunge_texture(rgb.shape[0], rgb.shape[1], style)
    # Warm tint slightly for vintage paper styles 1 & 3.
    if style in (1, 3):
        tex = np.clip(tex * np.array([1.05, 1.01, 0.92], dtype=np.float32)[None, None, :], 0.0, 1.0)

    mode = "overlay" if style in (2, 4) else "soft_light"
    out_srgb = blend_srgb_mode(srgb, tex, mode=mode, alpha=strength * 0.85)
    return np.ascontiguousarray(srgb_to_linear(out_srgb) + hdr_excess, dtype=np.float32)


def apply(rgb: np.ndarray, value: Any) -> np.ndarray:
    return apply_grunge(rgb, value) if isinstance(value, dict) else rgb


TOOL = ToolSpec(
    key="grunge",
    label="Grunge",
    category="style",
    group="style",
    order=88.0,
    is_scalar=False,
    maskable=False,
    ai_enabled=False,
    apply=apply,
    subtitle='Overlays film scratches and dust',
    tip='Composites deterministic procedural dust, paper grain, and vertical film scratch textures with brightness and contrast controls.',
    region='whole frame',
    sample_preset={'enabled': True, 'style': 2, 'brightness': 0, 'contrast': 14, 'texture_strength': 36},
)
