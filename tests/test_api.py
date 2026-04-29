"""
API tests — run with:  pytest tests/ -v

These run in GitHub Actions before every deploy.
If any test fails, the deployment is blocked.
"""

import sys
import os

# Make sure the app module is findable
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from fastapi.testclient import TestClient

# We patch the predictor so tests don't need the real model file
from unittest.mock import patch, MagicMock
from app.schemas import PredictResponse

MOCK_RESPONSE = PredictResponse(
    cement_kg=365.0,
    fine_agg_kg=712.0,
    coarse_agg_kg=1160.0,
    water_kg=190.0,
    ratio_fine=1.95,
    ratio_coarse=3.18,
    mix_label="1 : 1.95 : 3.18",
    total_kg=2427.0,
)

SAMPLE_PAYLOAD = {
    "coarse_type": "Crushed",
    "fine_type": "Natural",
    "max_agg_size": 20,
    "passing_0_6mm": 43.0,
    "target_strength": 38.0,
    "wc_ratio": 0.52,
    "water_kg": 190.0,
    "slump_mm": 120.0,
    "density_avg": 2440.0,
    "strength_7d": 28.0,
}


@pytest.fixture
def client():
    """Create a test client with a mocked predictor."""
    with patch("app.model.predictor") as mock_pred:
        mock_pred.is_loaded = True
        mock_pred.version   = "1.0.0-test"
        mock_pred.predict.return_value = MOCK_RESPONSE

        from app.main import app
        with TestClient(app) as c:
            yield c


# ── Endpoint Tests ────────────────────────────────────────────────────────────

def test_root(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "running" in res.json()["message"].lower()


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True


def test_predict_success(client):
    res = client.post("/predict", json=SAMPLE_PAYLOAD)
    assert res.status_code == 200
    body = res.json()
    assert "cement_kg"     in body
    assert "fine_agg_kg"   in body
    assert "coarse_agg_kg" in body
    assert "mix_label"     in body
    assert "ratio_fine"    in body
    assert "ratio_coarse"  in body


def test_predict_mix_label_format(client):
    res = client.post("/predict", json=SAMPLE_PAYLOAD)
    label = res.json()["mix_label"]
    parts = label.split(":")
    assert len(parts) == 3, f"Expected 3 parts in mix_label, got: {label}"


def test_predict_invalid_wc_ratio(client):
    bad = {**SAMPLE_PAYLOAD, "wc_ratio": 5.0}   # wc_ratio must be <= 1.0
    res = client.post("/predict", json=bad)
    assert res.status_code == 422                # Pydantic validation error


def test_predict_invalid_coarse_type(client):
    bad = {**SAMPLE_PAYLOAD, "coarse_type": "Gravel"}   # not in Literal
    res = client.post("/predict", json=bad)
    assert res.status_code == 422


def test_predict_missing_field(client):
    bad = {k: v for k, v in SAMPLE_PAYLOAD.items() if k != "water_kg"}
    res = client.post("/predict", json=bad)
    assert res.status_code == 422


def test_stats_endpoint(client):
    res = client.get("/stats")
    assert res.status_code == 200


# ── Business Logic Tests ──────────────────────────────────────────────────────

def test_cement_derived_from_wc():
    """Cement should equal water / wc_ratio when assumed_cement_kg is None."""
    water  = 190.0
    wc     = 0.52
    cement = round(water / wc, 0)
    assert cement == 365.0


def test_response_total_kg(client):
    res = client.post("/predict", json=SAMPLE_PAYLOAD)
    body = res.json()
    expected_total = (
        body["cement_kg"] + body["fine_agg_kg"] +
        body["coarse_agg_kg"] + body["water_kg"]
    )
    assert abs(body["total_kg"] - expected_total) < 0.5
