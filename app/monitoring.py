"""
Basic monitoring module.

In production you'd use Prometheus + Grafana or a SaaS like Datadog.
For now we:
  1. Append every prediction to a JSONL log file (one JSON object per line)
  2. Expose a /stats endpoint that reads that file and returns aggregates

This is intentionally simple — it runs without any external services.
"""

import json
import os
import logging
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

from app.schemas import PredictRequest, PredictResponse

logger = logging.getLogger("concrete_api.monitoring")

LOG_PATH = Path(os.getenv("PREDICTION_LOG", "logs/predictions.jsonl"))
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)


def log_prediction(req: PredictRequest, res: PredictResponse):
    """Append one prediction record to the JSONL log file."""
    record = {
        "ts":           datetime.now(timezone.utc).isoformat(),
        # Inputs
        "coarse_type":  req.coarse_type,
        "fine_type":    req.fine_type,
        "max_agg_size": req.max_agg_size,
        "target_strength": req.target_strength,
        "wc_ratio":     req.wc_ratio,
        "water_kg":     req.water_kg,
        "slump_mm":     req.slump_mm,
        "density_avg":  req.density_avg,
        # Outputs
        "cement_kg":    res.cement_kg,
        "fine_agg_kg":  res.fine_agg_kg,
        "coarse_agg_kg": res.coarse_agg_kg,
        "ratio_fine":   res.ratio_fine,
        "ratio_coarse": res.ratio_coarse,
    }
    try:
        with LOG_PATH.open("a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as exc:
        logger.warning(f"Could not write prediction log: {exc}")


def get_stats() -> dict:
    """
    Read the prediction log and return summary statistics.
    Called by GET /stats.

    Tracks:
    - Total predictions served
    - Average ratio_fine and ratio_coarse
    - Count per coarse/fine aggregate type
    - Min/Max of key outputs
    """
    if not LOG_PATH.exists():
        return {"total_predictions": 0, "message": "No predictions logged yet."}

    records = []
    with LOG_PATH.open() as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    if not records:
        return {"total_predictions": 0}

    ratio_fines   = [r["ratio_fine"]   for r in records]
    ratio_coarses = [r["ratio_coarse"] for r in records]

    coarse_counts = defaultdict(int)
    fine_counts   = defaultdict(int)
    for r in records:
        coarse_counts[r.get("coarse_type", "unknown")] += 1
        fine_counts[r.get("fine_type", "unknown")]     += 1

    return {
        "total_predictions": len(records),
        "ratio_fine": {
            "mean":  round(sum(ratio_fines) / len(ratio_fines), 3),
            "min":   round(min(ratio_fines), 3),
            "max":   round(max(ratio_fines), 3),
        },
        "ratio_coarse": {
            "mean":  round(sum(ratio_coarses) / len(ratio_coarses), 3),
            "min":   round(min(ratio_coarses), 3),
            "max":   round(max(ratio_coarses), 3),
        },
        "coarse_type_counts": dict(coarse_counts),
        "fine_type_counts":   dict(fine_counts),
        "first_prediction_at": records[0]["ts"],
        "last_prediction_at":  records[-1]["ts"],
    }
