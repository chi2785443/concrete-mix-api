# ── Stage 1: Build ──────────────────────────────────────────────────────────
# We use a slim Python image to keep the final image small
FROM python:3.11-slim AS builder

WORKDIR /build

# Install dependencies into a separate directory (for layer caching)
COPY requirements.txt .
RUN pip install --upgrade pip \
 && pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Stage 2: Runtime ─────────────────────────────────────────────────────────
FROM python:3.11-slim

# Create a non-root user — good security practice
RUN useradd --create-home appuser
WORKDIR /home/appuser/app
USER appuser

# Copy installed packages from builder stage
COPY --from=builder /install /usr/local

# Copy application code
COPY --chown=appuser:appuser app/        ./app/
COPY --chown=appuser:appuser model/      ./model/

# Create logs directory
RUN mkdir -p logs

# Render (and most cloud platforms) inject PORT via environment variable.
# Default to 8000 for local Docker runs.
ENV PORT=8000
ENV MODEL_PATH=model/concrete_mix_rf_model.joblib
ENV PREDICTION_LOG=logs/predictions.jsonl

EXPOSE $PORT

# Health check — Render uses this to confirm the container is alive
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT}/health')"

# Start the server
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
