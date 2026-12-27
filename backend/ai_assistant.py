"""Gemini 3.8 Flash structured-JSON edit assistant & mentor (registry-driven).

Strict rule: Gemini never modifies pixels directly. All available sliders,
ranges, hints, clamping, and badge formatting come from backend.tools.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from backend.tools import (
    AI_ALLOWED_KEYS,
    AI_MASK_ALLOWED_KEYS,
    MASKABLE_KEYS,
    TOOL_REGISTRY,
    format_value as format_slider_value,
    snap_and_clamp,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(ENV_PATH, override=False)

MODEL_NAME = "gemini-3.8-flash"

# Dynamically constructed Literal type synced with backend/tools/ plugins.
SliderName = Literal.__getitem__(AI_ALLOWED_KEYS)  # type: ignore[misc]


def _build_ranges_doc(keys: tuple[str, ...]) -> str:
    lines: list[str] = []
    for key in keys:
        spec = TOOL_REGISTRY[key]
        unit = spec.unit.strip()
        range_txt = f"{spec.min_val:g} to {spec.max_val:g}"
        if unit:
            range_txt += f" {unit}"
        step_txt = f"step {spec.step:g}" if spec.step is not None else ""
        detail = ", ".join(part for part in (step_txt, spec.ai_hint) if part)
        lines.append(f"   - `{key}`: {range_txt}" + (f" ({detail})" if detail else ""))
    return "\n".join(lines)


_ALL_RANGES_DOC = _build_ranges_doc(AI_ALLOWED_KEYS)
_MASK_RANGES_DOC = _build_ranges_doc(AI_MASK_ALLOWED_KEYS)

SYSTEM_INSTRUCTION = f"""You are the mathematical RAW photo grading assistant inside RawSeed.
You inspect the provided photo preview and the user's current slider values, then translate the user's plain-English request into exact slider values.

STRICT RULES:
1. NEVER redraw, generate, or hallucinate pixels. RawSeed only applies pure mathematical adjustments.
2. ONLY include the exact sliders the user explicitly asked to change (or the direct photographic term required by their request). Leave every unrelated slider completely untouched (omit it from `changes`).
   - Example: "recover the sky and lift the shadows" -> only `highlights` and `shadows`.
   - Example: "make it warmer" -> only `temperature`.
   - Example: "reset exposure" -> only `exposure` with value `0`.
3. Every `value` must be the NEW ABSOLUTE slider value (not a delta), accounting for the current slider values and the attached preview image.
4. Available sliders and valid ranges:
{_ALL_RANGES_DOC}
5. Keep `explanation` to ONE concise plain-English sentence (under ~110 characters).
6. If the user asks for something impossible or generative (e.g., remove an object/person, change the background, add clouds, crop), return `changes: []` and briefly explain in `explanation` that RawSeed only supports pure mathematical slider edits.
"""

MASK_SYSTEM_INSTRUCTION = f"""{SYSTEM_INSTRUCTION}
SELECTIVE BRUSH MASK MODE (ACTIVE):
- You are given TWO images:
  1. Image 1: the clean, un-tinted current photo (use this to judge true exposure, highlights, shadows, and white balance).
  2. Image 2: the same photo with a translucent RED overlay marking the user's painted brush mask.
- The slider values you return will be applied ONLY inside the masked red region using smooth OpenCV feathered alpha blending.
- Only use maskable tone/color/detail sliders:
{_MASK_RANGES_DOC}
"""

MENTOR_SYSTEM_INSTRUCTION = f"""You are a helpful, practical photography mentor inside RawSeed.
Your job is to inspect the provided photo preview and the user's current slider values, then offer non-destructive editing guidance using ONLY pure mathematical RAW sliders.

STRICT RULES:
1. NEVER redraw, generate, or suggest removing/replacing objects or pixels.
2. Analyze the photo's:
   - Exposure (overall brightness)
   - Dynamic range (highlights, shadows, whites, blacks)
   - White balance (temperature: warm/cool, tint: green/magenta)
   - Color balance (vibrance, saturation)
3. Write `diagnosis` as a SHORT 2-line summary (separated by a single newline) pointing out specifically what can be improved in this photo.
4. Return EXACTLY 3 genuinely distinct enhancement options tailored to this specific scene, such as:
   - Option 1: clean, faithful, natural correction
   - Option 2: complementary warmth/coolness or mood adjustment suited to the scene
   - Option 3: crisp contrast/clarity editorial look
5. Each option must include:
   - `title`: 2-4 words
   - `description`: 1 concise plain-English sentence explaining why this look works
   - `changes`: exact NEW ABSOLUTE slider values (not deltas), accounting for the current slider values.
6. Only use these tone/color/detail sliders:
{_MASK_RANGES_DOC}
7. Keep every value tasteful and photographic.
8. Ensure each option includes at least 2 meaningful slider changes distinct from the other options.
"""


class SliderChange(BaseModel):
    slider: SliderName  # type: ignore[valid-type]
    value: float = Field(description="Exact new absolute value for this slider.")


class AiEditResponse(BaseModel):
    explanation: str = Field(
        description="One concise plain-English line describing the changes made."
    )
    changes: list[SliderChange] = Field(
        default_factory=list,
        description="Only the exact sliders requested by the user. Leave unrelated sliders out.",
    )


class EnhancementOption(BaseModel):
    title: str = Field(description="Short distinct name, e.g. 'Clean Natural Fix'.")
    description: str = Field(
        description="One concise plain-English sentence describing the look and why it helps."
    )
    changes: list[SliderChange] = Field(
        default_factory=list,
        description="Exact new absolute slider values for this option (no geometry changes).",
    )


class SuggestEnhancementsResponse(BaseModel):
    diagnosis: str = Field(
        description="Short 2-line photography mentor diagnosis covering exposure, dynamic range, white balance, and color balance."
    )
    options: list[EnhancementOption] = Field(
        min_length=3,
        max_length=3,
        description="Exactly 3 distinct, non-destructive enhancement options.",
    )


class AiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or unconfigured."""


class AiRequestError(RuntimeError):
    """Raised when the Gemini API call or structured response parsing fails."""


def get_api_key() -> str | None:
    """Return GEMINI_API_KEY from environment/.env, or None if missing/placeholder."""
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if (not key or key.lower() == "your_api_key_here") and ENV_PATH.exists():
        # Re-read .env so replacing the placeholder works without restarting uvicorn.
        load_dotenv(ENV_PATH, override=True)
        key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or key.lower() == "your_api_key_here":
        return None
    return key


def _clean_one_line(text: str) -> str:
    line = re.sub(r"\s+", " ", (text or "").strip())
    return line.strip('"').strip("'")


def _clean_two_lines(text: str) -> str:
    raw_lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines()]
    lines = [ln for ln in raw_lines if ln]
    if not lines:
        return (
            "Exposure and dynamic range can be balanced further.\n"
            "Fine-tuning color and tone will add separation."
        )
    if len(lines) == 1:
        return lines[0]
    return "\n".join(lines[:2])


def sanitize_ai_response(
    raw: AiEditResponse,
    current_values: dict[str, float],
    *,
    allow_geometry: bool = True,
) -> dict[str, Any]:
    """Deduplicate, clamp, snap, and filter no-ops from a structured Gemini response."""
    latest: dict[str, float] = {}
    for change in raw.changes:
        slider = change.slider
        if slider not in TOOL_REGISTRY:
            continue
        if not allow_geometry and slider not in MASKABLE_KEYS:
            continue
        latest[slider] = snap_and_clamp(slider, change.value)

    formatted_changes: list[dict[str, Any]] = []
    for slider, new_val in latest.items():
        spec = TOOL_REGISTRY[slider]
        prev_val = snap_and_clamp(slider, float(current_values.get(slider, spec.default)))
        eps = spec.active_eps * 0.9 if spec.decimals > 0 else 0.05
        if abs(new_val - prev_val) < eps:
            continue
        formatted_changes.append(
            {
                "slider": slider,
                "label": spec.label,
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

    return {"explanation": explanation, "changes": formatted_changes}


def sanitize_suggestions_response(
    raw: SuggestEnhancementsResponse, current_values: dict[str, float]
) -> dict[str, Any]:
    """Validate, clamp, snap, and format the 3 mentor enhancement options."""
    if len(raw.options) != 3:
        raise AiRequestError(f"Expected 3 enhancement options, got {len(raw.options)}.")

    cleaned_options: list[dict[str, Any]] = []
    for idx, opt in enumerate(raw.options, start=1):
        sub = sanitize_ai_response(
            AiEditResponse(explanation=opt.description, changes=opt.changes),
            current_values,
            allow_geometry=False,
        )
        title = _clean_one_line(opt.title) or f"Option {idx}"
        cleaned_options.append(
            {
                "title": title,
                "description": sub["explanation"],
                "changes": sub["changes"],
            }
        )

    return {
        "diagnosis": _clean_two_lines(raw.diagnosis),
        "options": cleaned_options,
    }


def _build_user_prompt(
    prompt: str, current_values: dict[str, float], *, is_masked: bool = False
) -> str:
    keys = AI_MASK_ALLOWED_KEYS if is_masked else AI_ALLOWED_KEYS
    heading = (
        "Current slider values inside the active brush mask:"
        if is_masked
        else "Current slider values:"
    )
    lines = [heading]
    for slider in keys:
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


def suggest_enhancement_options(
    preview_jpeg: bytes, current_values: dict[str, float]
) -> dict[str, Any]:
    """Call Gemini 3.8 Flash as a photography mentor returning diagnosis + 3 options."""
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

    lines = ["Current global slider values:"]
    for slider in AI_MASK_ALLOWED_KEYS:
        val = snap_and_clamp(slider, float(current_values.get(slider, 0.0)))
        lines.append(f"- {slider}: {val}")
    lines.append("")
    lines.append(
        "Analyze exposure, dynamic range, white balance, and color balance. "
        "Return a 2-line diagnosis and exactly 3 distinct enhancement options."
    )
    user_message = "\n".join(lines)

    start = time.perf_counter()
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[
                types.Part.from_bytes(data=preview_jpeg, mime_type="image/jpeg"),
                user_message,
            ],
            config=types.GenerateContentConfig(
                system_instruction=MENTOR_SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=SuggestEnhancementsResponse,
                temperature=0.4,
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise AiRequestError("Gemini returned an empty suggestions response.")
        parsed = SuggestEnhancementsResponse.model_validate_json(raw_text)
    except AiRequestError:
        raise
    except Exception as exc:
        raise AiRequestError(f"Gemini suggestions failed: {exc}") from exc

    sanitized = sanitize_suggestions_response(parsed, current_values)
    sanitized["model"] = MODEL_NAME
    sanitized["latency_ms"] = int(round((time.perf_counter() - start) * 1000))
    return sanitized
