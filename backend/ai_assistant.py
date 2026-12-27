"""Gemini 3.8 Flash structured-JSON edit assistant for RawSeed (Layer 3).

Strict rule: Gemini never modifies pixels directly. It only returns exact
slider parameter values that are executed by the pure-math edit pipeline.
"""

from __future__ import annotations

import math
import os
import re
import time
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

# Load .env from workspace root on module import (no error if absent).
load_dotenv(ENV_PATH, override=False)

MODEL_NAME = "gemini-3.8-flash"

SliderName = Literal[
    "exposure",
    "contrast",
    "highlights",
    "shadows",
    "whites",
    "blacks",
    "ambiance",
    "temperature",
    "tint",
    "vibrance",
    "saturation",
    "clarity",
    "vignette",
    "straighten",
]

# Maps slider key -> (display label, min, max, step)
SLIDER_SPECS: dict[str, tuple[str, float, float, float]] = {
    "exposure": ("Exposure", -4.0, 4.0, 0.05),
    "contrast": ("Contrast", -100.0, 100.0, 1.0),
    "highlights": ("Highlights", -100.0, 100.0, 1.0),
    "shadows": ("Shadows", -100.0, 100.0, 1.0),
    "whites": ("Whites", -100.0, 100.0, 1.0),
    "blacks": ("Blacks", -100.0, 100.0, 1.0),
    "ambiance": ("Ambiance", -100.0, 100.0, 1.0),
    "temperature": ("Temperature", -100.0, 100.0, 1.0),
    "tint": ("Tint", -100.0, 100.0, 1.0),
    "vibrance": ("Vibrance", -100.0, 100.0, 1.0),
    "saturation": ("Saturation", -100.0, 100.0, 1.0),
    "clarity": ("Clarity", -100.0, 100.0, 1.0),
    "vignette": ("Vignette", -100.0, 100.0, 1.0),
    "straighten": ("Straighten", -45.0, 45.0, 0.1),
}

SYSTEM_INSTRUCTION = """You are the mathematical RAW photo grading assistant inside RawSeed.
You inspect the provided photo preview and the user's current slider values, then translate the user's plain-English request into exact slider values.

STRICT RULES:
1. NEVER redraw, generate, or hallucinate pixels. RawSeed only applies pure mathematical adjustments.
2. ONLY include the exact sliders the user explicitly asked to change (or the direct photographic term required by their request). Leave every unrelated slider completely untouched (omit it from `changes`).
   - Example: "recover the sky and lift the shadows" -> only `highlights` and `shadows`.
   - Example: "make it warmer" -> only `temperature`.
   - Example: "level the horizon slightly left" -> only `straighten`.
   - Example: "reset exposure" -> only `exposure` with value `0`.
3. Every `value` must be the NEW ABSOLUTE slider value (not a delta), accounting for the current slider values and the attached preview image.
4. Valid ranges:
   - `exposure`: -4.0 to +4.0 (EV stops, step 0.05)
   - `straighten`: -45.0 to +45.0 (degrees, step 0.1; positive rotates clockwise, negative counter-clockwise)
   - `contrast`, `highlights`, `shadows`, `whites`, `blacks`, `ambiance`, `temperature`, `tint`, `vibrance`, `saturation`, `clarity`, `vignette`: -100 to +100 (integers)
   - Note: `temperature` positive = warmer (amber), negative = cooler (blue).
   - Note: `tint` positive = magenta, negative = green.
   - Note: `vignette` negative = darker edges, positive = brighter edges.
5. Keep `explanation` to ONE concise plain-English sentence (under ~110 characters).
6. If the user asks for something impossible or generative (e.g., remove an object/person, change the background, add clouds, crop), return `changes: []` and briefly explain in `explanation` that RawSeed only supports pure mathematical slider edits.
"""

MASK_SYSTEM_INSTRUCTION = SYSTEM_INSTRUCTION + """
SELECTIVE BRUSH MASK MODE (ACTIVE):
- You are given TWO images:
  1. Image 1: the clean, un-tinted current photo (use this to judge true exposure, highlights, shadows, and white balance).
  2. Image 2: the same photo with a translucent RED overlay marking the user's painted brush mask.
- The slider values you return will be applied ONLY inside the masked red region using smooth OpenCV feathered alpha blending.
- Judge adjustments specifically for the masked subject/region (e.g., brighten the face inside the mask, recover the sky inside the mask).
- Do NOT include `straighten` or `crop` in `changes` for masked edits.
"""


class SliderChange(BaseModel):
    slider: SliderName
    value: float = Field(description="Exact new absolute value for this slider.")


class AiEditResponse(BaseModel):
    explanation: str = Field(
        description="One concise plain-English line describing the changes made."
    )
    changes: list[SliderChange] = Field(
        default_factory=list,
        description="Only the exact sliders requested by the user. Leave unrelated sliders out.",
    )


class AiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or unconfigured."""


class AiRequestError(RuntimeError):
    """Raised when the Gemini API call or structured response parsing fails."""


def get_api_key() -> str | None:
    """Return GEMINI_API_KEY from environment/.env, or None if missing/placeholder."""
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not key and ENV_PATH.exists():
        # Re-read .env once in case the user created it after starting the server.
        load_dotenv(ENV_PATH, override=False)
        key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or key.lower() == "your_api_key_here":
        return None
    return key


def snap_and_clamp(slider: str, raw_value: float) -> float:
    """Clamp raw slider value to its valid range and snap to its UI step."""
    _, lo, hi, step = SLIDER_SPECS[slider]
    if not math.isfinite(raw_value):
        return 0.0
    clamped = max(lo, min(hi, float(raw_value)))
    snapped = round(clamped / step) * step
    if slider == "exposure":
        return round(snapped, 2)
    if slider == "straighten":
        return round(snapped, 1)
    return float(int(round(snapped)))


def format_slider_value(slider: str, value: float) -> str:
    """Format a slider value cleanly for pill badges."""
    if slider == "exposure":
        return f"{value:+.2f} EV" if abs(value) >= 1e-4 else "0.00 EV"
    if slider == "straighten":
        return f"{value:+.1f}°" if abs(value) >= 0.05 else "0.0°"
    rounded = int(round(value))
    return f"{rounded:+d}" if rounded != 0 else "0"


def _clean_one_line(text: str) -> str:
    line = re.sub(r"\s+", " ", (text or "").strip())
    return line.strip('"').strip("'")


def sanitize_ai_response(
    raw: AiEditResponse,
    current_values: dict[str, float],
    *,
    allow_geometry: bool = True,
) -> dict[str, Any]:
    """Deduplicate, clamp, snap, and filter no-ops from a structured Gemini response."""
    latest: dict[str, float] = {}
    for change in raw.changes:
        if not allow_geometry and change.slider == "straighten":
            continue
        latest[change.slider] = snap_and_clamp(change.slider, change.value)

    formatted_changes: list[dict[str, Any]] = []
    for slider, new_val in latest.items():
        prev_raw = float(current_values.get(slider, 0.0))
        prev_val = snap_and_clamp(slider, prev_raw)
        eps = 0.01 if slider == "exposure" else 0.05
        if abs(new_val - prev_val) < eps:
            continue
        label = SLIDER_SPECS[slider][0]
        formatted_changes.append(
            {
                "slider": slider,
                "label": label,
                "value": new_val,
                "previous": prev_val,
                "formatted": format_slider_value(slider, new_val),
            }
        )

    explanation = _clean_one_line(raw.explanation)
    if not explanation:
        explanation = (
            "Applied the requested slider adjustments."
            if formatted_changes
            else "No slider changes were needed."
        )

    return {
        "explanation": explanation,
        "changes": formatted_changes,
    }


def _build_user_prompt(
    prompt: str, current_values: dict[str, float], *, is_masked: bool = False
) -> str:
    heading = (
        "Current slider values inside the active brush mask:"
        if is_masked
        else "Current slider values:"
    )
    lines = [heading]
    for slider in SLIDER_SPECS:
        if is_masked and slider == "straighten":
            continue
        val = snap_and_clamp(slider, float(current_values.get(slider, 0.0)))
        lines.append(f"- {slider}: {val}")
    lines.append("")
    if is_masked:
        lines.append(
            "Image 1 is the clean un-tinted photo. Image 2 shows the active brush mask in red."
        )
    lines.append(f"User request: {prompt.strip()}")
    lines.append(
        "Return JSON with a 1-line explanation and ONLY the sliders requested above."
    )
    return "\n".join(lines)


def suggest_edits(
    prompt: str,
    preview_jpeg: bytes,
    current_values: dict[str, float],
    mask_overlay_jpeg: bytes | None = None,
    is_masked: bool = False,
) -> dict[str, Any]:
    """Call Gemini 3.8 Flash with structured JSON output and return sanitized edits."""
    api_key = get_api_key()
    if not api_key:
        raise AiNotConfiguredError(
            "GEMINI_API_KEY is not set in .env. Copy .env.example to .env and add your key."
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise AiRequestError("google-genai package is not installed.") from exc

    use_mask = bool(is_masked and mask_overlay_jpeg)
    user_message = _build_user_prompt(prompt, current_values, is_masked=use_mask)
    contents: list[Any] = [types.Part.from_bytes(data=preview_jpeg, mime_type="image/jpeg")]
    if use_mask and mask_overlay_jpeg is not None:
        contents.append(types.Part.from_bytes(data=mask_overlay_jpeg, mime_type="image/jpeg"))
    contents.append(user_message)

    start = time.perf_counter()

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=MASK_SYSTEM_INSTRUCTION if use_mask else SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=AiEditResponse,
                temperature=0.1,
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise AiRequestError("Gemini returned an empty response.")
        parsed = AiEditResponse.model_validate_json(raw_text)
    except AiRequestError:
        raise
    except Exception as exc:
        raise AiRequestError(f"Gemini request failed: {exc}") from exc

    sanitized = sanitize_ai_response(parsed, current_values, allow_geometry=not use_mask)
    sanitized["masked"] = use_mask
    sanitized["model"] = MODEL_NAME
    sanitized["latency_ms"] = int(round((time.perf_counter() - start) * 1000))
    return sanitized
