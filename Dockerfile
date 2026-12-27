FROM python:3.12-slim

# System libraries for OpenCV, LibRaw/rawpy, and crisp TTF fonts (Text Overlay & EXIF Frames).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user required by Hugging Face Spaces (UID 1000).
RUN useradd -m -u 1000 appuser
WORKDIR /app

# Install Python dependencies cleanly from requirements.txt.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend and frontend source (secrets & local signatures are excluded via .dockerignore).
COPY backend ./backend
COPY frontend ./frontend

# Create writable directory for local signature uploads at runtime.
RUN mkdir -p /app/signatures && chown -R appuser:appuser /app

USER appuser

# Default port 7860 works on Hugging Face Spaces; Render/Railway override via PORT env var.
ENV PORT=7860
EXPOSE 7860

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
