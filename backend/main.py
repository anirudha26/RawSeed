"""FastAPI application for RawSeed (Layer 1)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from backend.image_engine import (
    ImageDecodeError,
    UnsupportedFormatError,
    cache,
    decode_and_cache,
    get_libraw_version,
    validate_extension,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="RawSeed", version="0.1.0")


@app.get("/api/health")
def health() -> dict:
    """Service health check and LibRaw version info."""
    return {
        "status": "ok",
        "libraw_version": get_libraw_version(),
        "has_image": cache.has_image(),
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
    """Return the cached 1200px JPEG working preview."""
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


# Mount static frontend last so /api/* routes always take precedence.
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
