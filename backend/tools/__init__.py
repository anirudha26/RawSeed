"""Auto-discovered central registry for RawSeed editing tool plugins."""

from __future__ import annotations

import importlib
import math
import pkgutil
from typing import Any

from backend.tools.base import ToolSpec

CATEGORY_ORDER: tuple[dict[str, str], ...] = (
    {"key": "light", "label": "Light"},
    {"key": "color", "label": "Color"},
    {"key": "detail", "label": "Detail"},
    {"key": "film", "label": "Film"},
    {"key": "crop", "label": "Crop"},
)


def _discover_tools() -> tuple[ToolSpec, ...]:
    """Import every module in backend/tools/ exposing a TOOL: ToolSpec constant."""
    discovered: dict[str, ToolSpec] = {}
    for mod_info in pkgutil.iter_modules(__path__):
        if mod_info.name.startswith("_") or mod_info.name == "base":
            continue
        module = importlib.import_module(f"{__name__}.{mod_info.name}")
        spec = getattr(module, "TOOL", None)
        if spec is None:
            continue
        if not isinstance(spec, ToolSpec):
            raise TypeError(
                f"Module backend.tools.{mod_info.name}.TOOL must be a ToolSpec instance."
            )
        if spec.key in discovered:
            raise ValueError(f"Duplicate tool key '{spec.key}' in backend/tools/.")
        discovered[spec.key] = spec

    return tuple(sorted(discovered.values(), key=lambda t: (t.order, t.key)))


ORDERED_TOOLS: tuple[ToolSpec, ...] = _discover_tools()
TOOL_REGISTRY: dict[str, ToolSpec] = {t.key: t for t in ORDERED_TOOLS}
SCALAR_TOOLS: tuple[ToolSpec, ...] = tuple(t for t in ORDERED_TOOLS if t.is_scalar)
MASKABLE_KEYS: frozenset[str] = frozenset(t.key for t in ORDERED_TOOLS if t.maskable)
GEOMETRY_KEYS: frozenset[str] = frozenset(
    t.key for t in ORDERED_TOOLS if t.category == "crop"
)
AI_ALLOWED_KEYS: tuple[str, ...] = tuple(
    t.key for t in ORDERED_TOOLS if t.ai_enabled and t.is_scalar
)
AI_MASK_ALLOWED_KEYS: tuple[str, ...] = tuple(
    t.key for t in ORDERED_TOOLS if t.ai_enabled and t.is_scalar and t.maskable
)


def get_tool(key: str) -> ToolSpec | None:
    return TOOL_REGISTRY.get(key)


def snap_and_clamp(key: str, raw_value: float) -> float:
    """Clamp raw scalar slider value to its valid range and snap to its UI step."""
    spec = TOOL_REGISTRY[key]
    if not math.isfinite(raw_value):
        return float(spec.default)
    lo = spec.min_val if spec.min_val is not None else -100.0
    hi = spec.max_val if spec.max_val is not None else 100.0
    step = spec.step if spec.step is not None else 1.0
    clamped = max(lo, min(hi, float(raw_value)))
    snapped = round(clamped / step) * step
    if spec.decimals <= 0:
        return float(int(round(snapped)))
    return round(snapped, spec.decimals)


def format_value(key: str, value: float) -> str:
    """Format a scalar tool value consistently for UI labels and pill badges."""
    spec = TOOL_REGISTRY[key]
    if spec.decimals > 0:
        eps = 10.0 ** (-(spec.decimals + 1))
        if abs(value) < eps:
            return f"{0.0:.{spec.decimals}f}{spec.unit}"
        return f"{value:+.{spec.decimals}f}{spec.unit}"
    rounded = int(round(value))
    return f"{rounded:+d}{spec.unit}" if rounded != 0 else f"0{spec.unit}"


def serialize_registry() -> dict[str, Any]:
    """Return JSON-serializable metadata for frontend & API consumers."""
    return {
        "groups": [
            {"key": "all", "label": "ALL"},
            {"key": "refine", "label": "REFINE"},
            {"key": "fix", "label": "FIX"},
            {"key": "style", "label": "STYLE"},
        ],
        "categories": list(CATEGORY_ORDER),
        "tools": [t.to_public_dict() for t in ORDERED_TOOLS],
    }
