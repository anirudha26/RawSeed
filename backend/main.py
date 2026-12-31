"""FastAPI application for RawSeed (Layers 1 & 2)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from backend.ai_assistant import (
    MODEL_NAME as AI_MODEL_NAME,
    AiNotConfiguredError,
    AiRateLimitError,
    AiRequestError,
    check_server_ai_rate_limit,
    get_api_key,
    suggest_edits,
    suggest_enhancement_options,
)
from backend.image_engine import (
    ImageDecodeError,
    RawSensorParamsRequiredError,
    UnsupportedFormatError,
    cache,
    decode_and_cache,
    decode_and_cache_overlay,
    decode_mask_png,
    decode_raw_sensor_and_cache,
    export_full_resolution,
    generate_contact_sheet,
    get_libraw_version,
    masks,
    overlays,
    process_batch_to_zip,
    render_ai_preview_jpegs,
    render_preview,
    validate_extension,
    validate_overlay_extension,
)
from backend.tools import TOOL_REGISTRY, serialize_registry
from backend.tools.lut3d import LutError, delete_lut, list_luts, save_cube_lut
from backend.tools.signature import (
    SignatureError,
    delete_signature,
    get_signature_bytes,
    list_signatures,
    save_signature_png,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class EditStep(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    type: str
    enabled: bool = True
    params: dict[str, float] = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def validate_tool_type(cls, v: str) -> str:
        if v not in TOOL_REGISTRY:
            raise ValueError(f"Unknown editing tool '{v}'.")
        return v


class MaskLayer(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    mask_id: str = Field(..., min_length=1, max_length=64)
    enabled: bool = True
    feather: float = Field(0.0, ge=0.0, le=100.0)
    luma_min: float = Field(0.0, ge=0.0, le=1.0)
    luma_max: float = Field(1.0, ge=0.0, le=1.0)
    luma_feather: float = Field(0.15, ge=0.0, le=0.5)
    edits: list[EditStep] = Field(default_factory=list)


class MaskCreateRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    mask_png_b64: str = Field(..., min_length=1)


class MaskUpdateRequest(BaseModel):
    mask_png_b64: str = Field(..., min_length=1)


class HealStroke(BaseModel):
    radius_norm: float = Field(0.03, ge=0.004, le=0.25)
    points: list[tuple[float, float]] = Field(default_factory=list)


class HealLayer(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    enabled: bool = True
    method: Literal["telea", "ns"] = "telea"
    strokes: list[HealStroke] = Field(default_factory=list)


class DoubleExposureLayer(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    overlay_id: str = Field(..., min_length=1, max_length=64)
    enabled: bool = True
    blend_mode: Literal[
        "normal", "screen", "add", "multiply", "overlay", "lighten", "darken"
    ] = "screen"
    opacity: float = Field(65.0, ge=0.0, le=100.0)
    scale: float = Field(1.0, ge=0.2, le=3.0)
    rotation: float = Field(0.0, ge=-180.0, le=180.0)
    offset_x: float = Field(0.0, ge=-1.5, le=1.5)
    offset_y: float = Field(0.0, ge=-1.5, le=1.5)


class RenderRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    edits: list[EditStep] = Field(default_factory=list)
    mask_layers: list[MaskLayer] = Field(default_factory=list)
    heal_layers: list[HealLayer] = Field(default_factory=list)
    double_exposure_layers: list[DoubleExposureLayer] = Field(default_factory=list)
    extra_layers: dict = Field(default_factory=dict)


class ExportRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    edits: list[EditStep] = Field(default_factory=list)
    mask_layers: list[MaskLayer] = Field(default_factory=list)
    heal_layers: list[HealLayer] = Field(default_factory=list)
    double_exposure_layers: list[DoubleExposureLayer] = Field(default_factory=list)
    extra_layers: dict = Field(default_factory=dict)
    format: Literal["jpeg", "tiff"] = "jpeg"
    preset: Literal["full", "ig_portrait", "story_9x16", "web_2mb", "print_300dpi"] = "full"


class AiEditRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    prompt: str = Field(..., min_length=1, max_length=600)
    edits: list[EditStep] = Field(default_factory=list)
    mask_layers: list[MaskLayer] = Field(default_factory=list)
    heal_layers: list[HealLayer] = Field(default_factory=list)
    double_exposure_layers: list[DoubleExposureLayer] = Field(default_factory=list)
    extra_layers: dict = Field(default_factory=dict)
    current_values: dict[str, float] = Field(default_factory=dict)
    active_mask_id: str | None = None
    active_mask_feather: float = Field(0.0, ge=0.0, le=100.0)


class SuggestOptionsRequest(BaseModel):
    image_id: str = Field(..., min_length=1, max_length=128)
    edits: list[EditStep] = Field(default_factory=list)
    mask_layers: list[MaskLayer] = Field(default_factory=list)
    heal_layers: list[HealLayer] = Field(default_factory=list)
    double_exposure_layers: list[DoubleExposureLayer] = Field(default_factory=list)
    extra_layers: dict = Field(default_factory=dict)
    current_values: dict[str, float] = Field(default_factory=dict)


EXPORT_SEMAPHORE: asyncio.Semaphore | None = None
_export_active = 0
_export_waiting = 0


def _get_export_semaphore() -> asyncio.Semaphore:
    global EXPORT_SEMAPHORE
    if EXPORT_SEMAPHORE is None:
        EXPORT_SEMAPHORE = asyncio.Semaphore(1)
    return EXPORT_SEMAPHORE


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global EXPORT_SEMAPHORE
    EXPORT_SEMAPHORE = asyncio.Semaphore(1)
    try:
        yield
    finally:
        cache.clear_all()


app = FastAPI(title="RawSeed", version="1.0.0", lifespan=_lifespan)


@app.get("/")
def serve_landing() -> FileResponse:
    """Public cover page introducing RawSeed to rookie photographers."""
    return FileResponse(FRONTEND_DIR / "landing.html", media_type="text/html")


@app.get("/editor")
def serve_editor() -> FileResponse:
    """Serve the full 70/30 Pro Darkroom editor directly (no login required)."""
    return FileResponse(FRONTEND_DIR / "index.html", media_type="text/html")


@app.get("/api/health")
def health() -> dict:
    """Service health check, LibRaw version, cache stats, and AI configuration status."""
    return {
        "status": "ok",
        "libraw_version": get_libraw_version(),
        "has_image": cache.has_image(),
        "ai_configured": bool(get_api_key()),
        "ai_model": AI_MODEL_NAME,
        "tool_count": len(TOOL_REGISTRY),
        "cache": cache.stats(),
    }


@app.get("/api/queue-status")
def queue_status() -> dict:
    """Expose live export semaphore contention and bounded cache telemetry."""
    return {
        "busy": _export_active > 0 or _export_waiting > 0,
        "active": _export_active,
        "waiting": _export_waiting,
        "cache": cache.stats(),
    }


@app.get("/api/tools")
def list_tools() -> dict:
    """Return the central editing tool registry for frontend UI & Edit Stack."""
    return serialize_registry()


@app.post("/api/upload")
async def upload_image(request: Request, file: UploadFile = File(...)) -> dict:
    """Accept a RAW or JPEG upload, memmap-cache uint16 buffer, and return preview metadata."""
    filename = file.filename or ""
    session_id = request.headers.get("X-Session-ID") or "default"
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
        cached = await run_in_threadpool(decode_and_cache, filename, data, session_id)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except RawSensorParamsRequiredError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "requires_raw_params": True,
                "filename": Path(filename).name,
                "file_size": len(data),
                "detail": str(exc),
            },
        )
    except ImageDecodeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return cached.to_metadata()


@app.post("/api/upload-raw-sensor")
async def upload_raw_sensor(
    request: Request,
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...),
    bit_depth: int = Form(16),
    endianness: str = Form("little"),
    bayer_pattern: str = Form("RGGB"),
) -> dict:
    """Decode a headerless raw sensor dump using user-supplied geometry & Bayer layout."""
    filename = file.filename or "sensor.raw"
    session_id = request.headers.get("X-Session-ID") or "default"
    try:
        data = await file.read()
    finally:
        await file.close()

    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        cached = await run_in_threadpool(
            decode_raw_sensor_and_cache,
            filename,
            data,
            width=width,
            height=height,
            bit_depth=bit_depth,
            endianness=endianness,
            bayer_pattern=bayer_pattern,
            session_id=session_id,
        )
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


@app.post("/api/masks")
async def create_mask(req: MaskCreateRequest) -> dict:
    """Decode and cache a 0-255 grayscale PNG brush mask for the active image."""
    if cache.get(req.image_id) is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")
    try:
        mask_u8, coverage_pct = await run_in_threadpool(decode_mask_png, req.mask_png_b64)
    except ImageDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mask_id = masks.create(req.image_id, mask_u8)
    h, w = mask_u8.shape[:2]
    return {
        "mask_id": mask_id,
        "width": w,
        "height": h,
        "coverage_pct": coverage_pct,
    }


@app.put("/api/masks/{mask_id}")
async def update_mask(mask_id: str, req: MaskUpdateRequest) -> dict:
    """Replace an existing cached brush mask with updated strokes."""
    try:
        mask_u8, coverage_pct = await run_in_threadpool(decode_mask_png, req.mask_png_b64)
    except ImageDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not masks.update(mask_id, mask_u8):
        raise HTTPException(status_code=404, detail="Mask not found.")

    h, w = mask_u8.shape[:2]
    return {
        "mask_id": mask_id,
        "width": w,
        "height": h,
        "coverage_pct": coverage_pct,
    }


@app.delete("/api/masks/{mask_id}")
def delete_mask(mask_id: str) -> dict:
    """Delete a cached brush mask and release its memory."""
    if not masks.delete(mask_id):
        raise HTTPException(status_code=404, detail="Mask not found.")
    return {"deleted": True, "mask_id": mask_id}


@app.post("/api/overlays")
async def upload_overlay(
    image_id: str = Form(...),
    file: UploadFile = File(...),
) -> dict:
    """Upload and cache a second RAW/JPEG/PNG image for Double Exposure."""
    if cache.get(image_id) is None:
        raise HTTPException(status_code=404, detail="Base image not found or replaced.")

    filename = file.filename or ""
    try:
        validate_overlay_extension(filename)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    try:
        data = await file.read()
    finally:
        await file.close()

    if not data:
        raise HTTPException(status_code=400, detail="Uploaded overlay file is empty.")

    try:
        ov = await run_in_threadpool(decode_and_cache_overlay, image_id, filename, data)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except ImageDecodeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "overlay_id": ov.overlay_id,
        "filename": ov.filename,
        "width": ov.width,
        "height": ov.height,
        "preview_url": f"/api/overlays/{ov.overlay_id}/preview",
    }


@app.get("/api/overlays/{overlay_id}/preview")
def get_overlay_preview(overlay_id: str) -> Response:
    """Return cached JPEG preview of an overlay image."""
    ov = overlays.get(overlay_id)
    if ov is None:
        raise HTTPException(status_code=404, detail="Overlay not found.")
    return Response(
        content=ov.preview_jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.delete("/api/overlays/{overlay_id}")
def delete_overlay(overlay_id: str) -> dict:
    """Remove a cached Double Exposure overlay and free its memory."""
    if not overlays.delete(overlay_id):
        raise HTTPException(status_code=404, detail="Overlay not found.")
    return {"deleted": True, "overlay_id": overlay_id}


@app.get("/api/signatures")
def get_signatures() -> dict:
    """List saved local PNG signatures from signatures/."""
    return {"signatures": list_signatures()}


@app.post("/api/signatures")
async def upload_signature(file: UploadFile = File(...)) -> dict:
    """Upload and save a transparent PNG signature locally (auto-trimmed RGBA)."""
    raw = await file.read()
    try:
        return await run_in_threadpool(save_signature_png, raw, file.filename or "signature.png")
    except SignatureError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/signatures/{sig_id}/image")
def get_signature_image(sig_id: str) -> Response:
    """Serve a saved signature PNG for thumbnail library & drag preview."""
    data = get_signature_bytes(sig_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Signature not found.")
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.delete("/api/signatures/{sig_id}")
def remove_signature(sig_id: str) -> dict:
    """Delete a saved PNG signature from the local signatures/ library."""
    if not delete_signature(sig_id):
        raise HTTPException(status_code=404, detail="Signature not found.")
    return {"deleted": True, "id": sig_id}


@app.get("/api/luts")
def get_luts() -> dict:
    """List saved .CUBE 3D LUTs from local luts/."""
    return {"luts": list_luts()}


@app.post("/api/luts")
async def upload_lut(file: UploadFile = File(...)) -> dict:
    """Upload, parse, validate, and save a .CUBE 3D LUT locally."""
    raw = await file.read()
    try:
        return await run_in_threadpool(save_cube_lut, raw, file.filename or "look.cube")
    except LutError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/luts/{lut_id}")
def remove_lut(lut_id: str) -> dict:
    """Delete a saved .CUBE 3D LUT."""
    if not delete_lut(lut_id):
        raise HTTPException(status_code=404, detail="LUT not found.")
    return {"deleted": True, "id": lut_id}


@app.post("/api/render")
async def render_image(req: RenderRequest) -> Response:
    """Render global edits, heal, masks, double exposures, and film/grain."""
    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    edits_payload = [step.model_dump() for step in req.edits]
    masks_payload = [layer.model_dump() for layer in req.mask_layers]
    heals_payload = [layer.model_dump() for layer in req.heal_layers]
    de_payload = [layer.model_dump() for layer in req.double_exposure_layers]
    try:
        jpeg_bytes, out_w, out_h, render_ms = await run_in_threadpool(
            render_preview,
            cached,
            edits_payload,
            masks_payload,
            heals_payload,
            de_payload,
            req.extra_layers,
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
    """Apply full stack (incl. double exposures & film grain) at full resolution."""
    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    global _export_active, _export_waiting
    edits_payload = [step.model_dump() for step in req.edits]
    masks_payload = [layer.model_dump() for layer in req.mask_layers]
    heals_payload = [layer.model_dump() for layer in req.heal_layers]
    de_payload = [layer.model_dump() for layer in req.double_exposure_layers]
    sem = _get_export_semaphore()
    was_queued = sem.locked() or _export_active > 0
    _export_waiting += 1
    try:
        async with sem:
            _export_waiting = max(0, _export_waiting - 1)
            _export_active += 1
            try:
                data, media_type, out_name, out_w, out_h, export_ms, prov_sha = await run_in_threadpool(
                    export_full_resolution,
                    cached,
                    edits_payload,
                    req.format,
                    masks_payload,
                    heals_payload,
                    de_payload,
                    req.extra_layers,
                    req.preset,
                )
            finally:
                _export_active = max(0, _export_active - 1)
    except Exception as exc:
        _export_waiting = max(0, _export_waiting - 1)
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
            "X-Export-Queued": "1" if was_queued else "0",
            "X-Output-Width": str(out_w),
            "X-Output-Height": str(out_h),
            "X-RawSeed-Provenance-SHA256": prov_sha,
        },
    )


@app.post("/api/batch-export")
async def batch_export(
    files: list[UploadFile] = File(...),
    edits_json: str = Form("[]"),
    extra_layers_json: str = Form("{}"),
    format: str = Form("jpeg"),
    preset: str = Form("full"),
) -> Response:
    """Apply the current edit recipe & watermark across up to 25 photos into one .ZIP."""
    import json

    try:
        edits_payload = json.loads(edits_json) if edits_json else []
        extra_payload = json.loads(extra_layers_json) if extra_layers_json else {}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid edit payload: {exc}") from exc

    loaded: list[tuple[str, bytes]] = []
    for f in files:
        try:
            loaded.append((f.filename or "photo.jpg", await f.read()))
        finally:
            await f.close()

    global _export_active, _export_waiting
    sem = _get_export_semaphore()
    was_queued = sem.locked() or _export_active > 0
    _export_waiting += 1
    try:
        async with sem:
            _export_waiting = max(0, _export_waiting - 1)
            _export_active += 1
            try:
                zip_bytes, count, errs = await run_in_threadpool(
                    process_batch_to_zip,
                    loaded,
                    edits_payload,
                    extra_payload,
                    format,
                    preset,
                )
            finally:
                _export_active = max(0, _export_active - 1)
    except ImageDecodeError as exc:
        _export_waiting = max(0, _export_waiting - 1)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="rawseed_batch.zip"',
            "X-Batch-Count": str(count),
            "X-Batch-Errors": str(len(errs)),
            "X-Export-Queued": "1" if was_queued else "0",
        },
    )


@app.post("/api/contact-sheet")
async def contact_sheet(
    files: list[UploadFile] = File(...),
    layout: str = Form("3x2"),
    theme: str = Form("paper"),
    captions: str = Form("true"),
    title: str = Form("RAWSEED CONTACT SHEET"),
) -> Response:
    """Arrange up to 12 RAW/JPEG photos into a monochrome-framed contact sheet JPEG."""
    loaded: list[tuple[str, bytes]] = []
    for f in files:
        try:
            loaded.append((f.filename or "photo.jpg", await f.read()))
        finally:
            await f.close()

    global _export_active, _export_waiting
    show_cap = captions.strip().lower() not in ("0", "false", "no", "off")
    sem = _get_export_semaphore()
    was_queued = sem.locked() or _export_active > 0
    _export_waiting += 1
    try:
        async with sem:
            _export_waiting = max(0, _export_waiting - 1)
            _export_active += 1
            try:
                jpg_bytes = await run_in_threadpool(
                    generate_contact_sheet,
                    loaded,
                    layout,
                    theme,
                    show_cap,
                    title,
                )
            finally:
                _export_active = max(0, _export_active - 1)
    except ImageDecodeError as exc:
        _export_waiting = max(0, _export_waiting - 1)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return Response(
        content=jpg_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="rawseed_contact_sheet.jpg"',
            "X-Export-Queued": "1" if was_queued else "0",
        },
    )


@app.post("/api/ai-edit")
async def ai_edit(request: Request, req: AiEditRequest) -> dict:
    """Translate a plain-English edit request into structured slider changes via Gemini."""
    prompt = req.prompt.strip()
    byok_key = (request.headers.get("X-Gemini-Key") or "").strip() or None
    if not byok_key:
        try:
            check_server_ai_rate_limit(request.client.host if request.client else "unknown")
        except AiRateLimitError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
    if not prompt:
        raise HTTPException(status_code=400, detail="Please enter an edit instruction.")

    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    is_masked = bool(req.active_mask_id)
    if is_masked and masks.get(req.active_mask_id, image_id=req.image_id) is None:
        raise HTTPException(status_code=404, detail="Active brush mask not found.")

    edits_payload = [step.model_dump() for step in req.edits]
    masks_payload = [layer.model_dump() for layer in req.mask_layers]
    heals_payload = [layer.model_dump() for layer in req.heal_layers]
    de_payload = [layer.model_dump() for layer in req.double_exposure_layers]
    try:
        clean_jpeg, overlay_jpeg = await run_in_threadpool(
            render_ai_preview_jpegs,
            cached,
            edits_payload,
            masks_payload,
            req.active_mask_id,
            req.active_mask_feather,
            heal_layers=heals_payload,
            double_exposure_layers=de_payload,
            extra_layers=req.extra_layers,
        )
        result = await run_in_threadpool(
            suggest_edits,
            prompt,
            clean_jpeg,
            req.current_values,
            overlay_jpeg,
            is_masked,
            byok_key,
        )
    except AiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AiRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.post("/api/suggest-options")
async def suggest_options(request: Request, req: SuggestOptionsRequest) -> dict:
    """Ask Gemini photography mentor for a 2-line diagnosis + 3 enhancement options."""
    byok_key = (request.headers.get("X-Gemini-Key") or "").strip() or None
    if not byok_key:
        try:
            check_server_ai_rate_limit(request.client.host if request.client else "unknown")
        except AiRateLimitError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
    cached = cache.get(req.image_id)
    if cached is None:
        raise HTTPException(status_code=404, detail="Image not found or replaced.")

    edits_payload = [step.model_dump() for step in req.edits]
    masks_payload = [layer.model_dump() for layer in req.mask_layers]
    heals_payload = [layer.model_dump() for layer in req.heal_layers]
    de_payload = [layer.model_dump() for layer in req.double_exposure_layers]
    try:
        clean_jpeg, _ = await run_in_threadpool(
            render_ai_preview_jpegs,
            cached,
            edits_payload,
            masks_payload,
            heal_layers=heals_payload,
            double_exposure_layers=de_payload,
            extra_layers=req.extra_layers,
        )
        result = await run_in_threadpool(
            suggest_enhancement_options, clean_jpeg, req.current_values, byok_key
        )
    except AiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AiRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


# Mount static frontend last so /api/* routes always take precedence.
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
