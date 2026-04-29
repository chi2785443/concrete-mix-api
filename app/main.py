"""
Concrete Mix Ratio Prediction API
==================================
FastAPI backend that serves a trained Random Forest model.
"""

import time
import uuid
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.schemas import PredictRequest, PredictResponse, HealthResponse
from app.model import predictor
from app.monitoring import log_prediction, get_stats

# ─── Configure Logging ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("concrete_api")


# ─── Lifespan (startup / shutdown) ──────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Starting Concrete Mix Prediction API")
    predictor.load()          # Load model once at startup
    logger.info("✅ Model loaded and ready")
    yield
    logger.info("🛑 Shutting down API")


# ─── App Definition ──────────────────────────────────────────────────────────
app = FastAPI(
    title="Concrete Mix Ratio Prediction API",
    description=(
        "Predicts the Cement : Fine Aggregate : Coarse Aggregate mix ratio "
        "using a trained Random Forest model."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Allow Flutter app (and any origin during development) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # Tighten this in production to your Flutter domain
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Middleware: request timing & correlation ID ─────────────────────────────
@app.middleware("http")
async def add_request_metadata(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()

    response = await call_next(request)

    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Response-Time-ms"] = str(duration_ms)
    logger.info(
        f"[{request_id}] {request.method} {request.url.path} "
        f"→ {response.status_code} ({duration_ms} ms)"
    )
    return response


# ─── Routes ──────────────────────────────────────────────────────────────────
@app.get("/", tags=["Root"])
def root():
    return {"message": "Concrete Mix Ratio Prediction API is running. Visit /docs for usage."}


@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health():
    """Returns API health status and basic model info."""
    return HealthResponse(
        status="ok",
        model_loaded=predictor.is_loaded,
        model_version=predictor.version,
    )


@app.post("/predict", response_model=PredictResponse, tags=["Prediction"])
def predict(payload: PredictRequest):
    """
    Predict the concrete mix ratio.

    Returns:
    - **cement_kg**: Estimated cement content (Kg/m³)
    - **fine_agg_kg**: Predicted fine aggregate (Kg/m³)
    - **coarse_agg_kg**: Predicted coarse aggregate (Kg/m³)
    - **ratio_fine**: Fine aggregate / Cement
    - **ratio_coarse**: Coarse aggregate / Cement
    - **mix_label**: Human-readable ratio string e.g. "1 : 1.95 : 3.18"
    """
    if not predictor.is_loaded:
        raise HTTPException(status_code=503, detail="Model not loaded yet. Try again shortly.")

    try:
        result = predictor.predict(payload)
        log_prediction(payload, result)           # Write to monitoring log
        logger.info(
            f"Prediction: cement={result.cement_kg:.0f} "
            f"fine={result.fine_agg_kg:.0f} coarse={result.coarse_agg_kg:.0f}"
        )
        return result

    except Exception as exc:
        logger.error(f"Prediction error: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(exc)}")


@app.get("/stats", tags=["Monitoring"])
def stats():
    """Returns basic monitoring stats: total requests, average ratios, etc."""
    return get_stats()
