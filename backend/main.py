"""FastAPI application for RawSeed (Layers 1 & 2)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.ai_assistant import (
    MODEL_NAME as AI_MODEL_NAME,
    AiNotConfiguredError,
    AiRequestError,
    get_api_key,
    suggest_edits,
)
from backend.image_engine import (
    ImageDecodeError,
    UnsupportedFormatError,
    cache,
    decode_and_cache,
    export_full_resolution,
    get_libraw_version,
    render_ai_preview_jpeg,
    render_preview,
    validate_extension,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

EditType = Literal[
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
    "crop",
]


class EditStep(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    type: EditType
    enabled: bool = True
    params: dict[str, float] = Field(default_factory=dict)


class RenderRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    edits: list[EditStep] = Field(default_factory=list)


class ExportRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    edits: list[EditStep] = Field(default_factory=list)
    format: Literal["jpeg", "tiff"] = "jpeg"


class AiEditRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    prompt: str = Field(..., min_length=1, max_length=600)
    edits: list[EditStep] = Field(default_factory=list)
    current_values: dict[str, float] = Field(default_factory=dict)


app = FastAPI(title="RawSeed", version="0.3.0")


@app.get("/api/health")
def health() -> dict:
    """Service health check, LibRaw version, and AI configuration status."""
    return {
        "status": "ok",
        "libraw_version": get_libraw_version(),
        "has_image": cache.has_image(),
        "ai_configured": bool(get_api_key()),
        "ai_model": AI_MODEL_NAME,
    }


@app.post("/api/upload")
async def upload_image(file: UploadFile = File(...)) -> dict:
    """Accept a RAW or JPEG upload, cache 16-bit image, and return preview metadata."""
    filename = file.filename or ""
    try:
        validate_extension(filename)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    try:
        data = await file.read()
    finally:
        await file.close()

    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        cached = await run_in_threadpool(decode_and_cache, filename, data)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except ImageDecodeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return cached.to_metadata()


@app.get("/api/preview/{image_id}")
def get_preview(image_id: str) -> Response:
    """Return the unedited cached 1200px JPEG working preview."""
    cached = cache.get(image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")
    return Response(
        content=cached.preview_jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/info/{image_id}")
def get_info(image_id: str) -> dict:
    """Return metadata for the active cached image."""
    cached = cache.get(image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")
    return cached.to_metadata()


@app.post("/api/render")
async def render_image(req: RenderRequest) -> Response:
    """Render the current non-destructive edit stack on the 1200px preview buffer."""
    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    edits_payload = [step.model_dump() for step in req.edits]
    try:
        jpeg_bytes, out_w, out_h, render_ms = await run_in_threadpool(
            render_preview, cached, edits_payload
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Render failed: {exc}") from exc

    return Response(
        content=jpeg_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Render-Ms": str(render_ms),
            "X-Output-Width": str(out_w),
            "X-Output-Height": str(out_h),
        },
    )


@app.post("/api/export")
async def export_image(req: ExportRequest) -> Response:
    """Apply the edit stack to the cached full-resolution 16-bit array and download."""
    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    edits_payload = [step.model_dump() for step in req.edits]
    try:
        data, media_type, out_name, out_w, out_h, export_ms = await run_in_threadpool(
            export_full_resolution, cached, edits_payload, req.format
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export failed: {exc}") from exc

    safe_ascii = out_name.encode("ascii", errors="ignore").decode("ascii") or (
        "rawseed_edited.tif" if req.format == "tiff" else "rawseed_edited.jpg"
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": (
                f'attachment; filename="{safe_ascii}"; '
                f"filename*=UTF-8''{quote(out_name)}"
            ),
            "X-Export-Ms": str(export_ms),
            "X-Output-Width": str(out_w),
            "X-Output-Height": str(out_h),
        },
    )


@app.post("/api/ai-edit")
async def ai_edit(req: AiEditRequest) -> dict:
    """Translate a plain-English edit request into structured slider changes via Gemini."""
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Please enter an edit instruction.")

    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    edits_payload = [step.model_dump() for step in req.edits]
    try:
        preview_jpeg = await run_in_threadpool(
            render_ai_preview_jpeg, cached, edits_payload
        )
        result = await run_in_threadpool(
            suggest_edits, prompt, preview_jpeg, req.current_values
        )
    except AiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AiRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


# Mount static frontend last so /api/* routes always take precedence.
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
