"""
Model loading and prediction logic.
The Predictor class is a singleton — loaded once at startup and reused.
"""

import os
import logging
import warnings

import joblib
import numpy as np
import pandas as pd

from app.schemas import PredictRequest, PredictResponse

logger = logging.getLogger("concrete_api.model")

# The exact feature column order the model was trained on.
# IMPORTANT: must match what pd.get_dummies produced during training.
FEATURE_COLUMNS = [
    "max_agg_size_mm",
    "passing_0_6mm_pct",
    "target_strength",
    "wc_ratio",
    "water_kg",
    "slump_mm",
    "density_avg",
    "strength_7d",
    "paste_volume",
    "fine_fraction",
    "binder_efficiency",
    "coarse_agg_type_Natural",   # 1 if Natural, 0 if Crushed
    "fine_agg_type_Natural",     # 1 if Natural, 0 if Crushed
]

MODEL_PATH = os.getenv("MODEL_PATH", "model/concrete_mix_rf_model.joblib")
MODEL_VERSION = os.getenv("MODEL_VERSION", "1.0.0")


class Predictor:
    """Wraps the sklearn model with a clean predict() interface."""

    def __init__(self):
        self._model = None
        self.version = MODEL_VERSION

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def load(self):
        """Load model from disk. Called once at API startup."""
        if not os.path.exists(MODEL_PATH):
            logger.error(f"Model file not found at: {MODEL_PATH}")
            raise FileNotFoundError(f"Model not found: {MODEL_PATH}")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self._model = joblib.load(MODEL_PATH)

        logger.info(f"Model loaded from {MODEL_PATH} (version={self.version})")

    def predict(self, req: PredictRequest) -> PredictResponse:
        """
        Run the full prediction pipeline:
        1. Derive engineered features from raw inputs
        2. Build the DataFrame in the correct column order
        3. Run the model
        4. Return structured response
        """
        # ── 1. Derive cement estimate ────────────────────────────────────────
        cement = (
            req.assumed_cement_kg
            if req.assumed_cement_kg
            else round(req.water_kg / req.wc_ratio, 0)
        )

        # ── 2. Engineer features ─────────────────────────────────────────────
        total_agg_est  = req.density_avg - cement - req.water_kg
        fine_frac      = min(max(req.passing_0_6mm / 100.0, 0.3), 0.6)
        paste_volume   = cement + req.water_kg
        agg_to_cement  = total_agg_est / cement
        binder_eff     = req.target_strength / cement

        # ── 3. Build input DataFrame (exact column order matters!) ────────────
        input_dict = {
            "max_agg_size_mm":        req.max_agg_size,
            "passing_0_6mm_pct":      req.passing_0_6mm,
            "target_strength":        req.target_strength,
            "wc_ratio":               req.wc_ratio,
            "water_kg":               req.water_kg,
            "slump_mm":               req.slump_mm,
            "density_avg":            req.density_avg,
            "strength_7d":            req.strength_7d,
            "paste_volume":           paste_volume,
            "fine_fraction":          fine_frac,
            "binder_efficiency":      binder_eff,
            "coarse_agg_type_Natural": 1 if req.coarse_type == "Natural" else 0,
            "fine_agg_type_Natural":   1 if req.fine_type   == "Natural" else 0,
        }

        X = pd.DataFrame([input_dict], columns=FEATURE_COLUMNS)

        # ── 4. Predict ───────────────────────────────────────────────────────
        pred = self._model.predict(X)[0]
        ratio_fine, ratio_coarse = float(pred[0]), float(pred[1])

        fine_agg   = round(cement * ratio_fine,   1)
        coarse_agg = round(cement * ratio_coarse, 1)
        total_kg   = round(cement + fine_agg + coarse_agg + req.water_kg, 1)

        return PredictResponse(
            cement_kg     = round(cement, 1),
            fine_agg_kg   = fine_agg,
            coarse_agg_kg = coarse_agg,
            water_kg      = req.water_kg,
            ratio_fine    = round(ratio_fine, 3),
            ratio_coarse  = round(ratio_coarse, 3),
            mix_label     = f"1 : {ratio_fine:.2f} : {ratio_coarse:.2f}",
            total_kg      = total_kg,
        )


# Singleton instance — imported by main.py
predictor = Predictor()
