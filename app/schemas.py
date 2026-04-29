"""
Pydantic schemas — define and validate request/response shapes.
FastAPI uses these to auto-generate the /docs UI and enforce types.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Literal


class PredictRequest(BaseModel):
    """All parameters needed to predict a concrete mix ratio."""

    coarse_type: Literal["Crushed", "Natural"] = Field(
        ..., description="Type of coarse aggregate", example="Crushed"
    )
    fine_type: Literal["Crushed", "Natural"] = Field(
        ..., description="Type of fine aggregate", example="Natural"
    )
    max_agg_size: Literal[20, 40] = Field(
        ..., description="Maximum size of coarse aggregate in mm", example=20
    )
    passing_0_6mm: float = Field(
        ..., ge=0, le=100, description="% of fine aggregate passing 0.6mm sieve", example=43.0
    )
    target_strength: float = Field(
        ..., gt=0, le=100, description="Target mean compressive strength (N/mm²)", example=38.0
    )
    wc_ratio: float = Field(
        ..., gt=0, le=1.0, description="Water-Cement ratio", example=0.52
    )
    water_kg: float = Field(
        ..., gt=0, le=350, description="Water content (Kg/m³)", example=190.0
    )
    slump_mm: float = Field(
        ..., ge=0, le=300, description="Workability slump (mm)", example=120.0
    )
    density_avg: float = Field(
        ..., gt=2000, le=2700, description="Expected hardened concrete density (Kg/m³)", example=2440.0
    )
    strength_7d: float = Field(
        ..., gt=0, le=80, description="Expected 7-day compressive strength (N/mm²)", example=28.0
    )
    assumed_cement_kg: float | None = Field(
        None, gt=0, le=600,
        description="Optional: override cement content. If omitted, derived from water/wc_ratio.",
        example=None
    )

    model_config = {"json_schema_extra": {
        "example": {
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
    }}


class PredictResponse(BaseModel):
    """The predicted mix design returned to the client."""

    cement_kg: float = Field(..., description="Cement content (Kg/m³)")
    fine_agg_kg: float = Field(..., description="Fine aggregate (Kg/m³)")
    coarse_agg_kg: float = Field(..., description="Coarse aggregate (Kg/m³)")
    water_kg: float = Field(..., description="Water content (Kg/m³) — echoed from input")
    ratio_fine: float = Field(..., description="Fine aggregate / Cement ratio")
    ratio_coarse: float = Field(..., description="Coarse aggregate / Cement ratio")
    mix_label: str = Field(..., description="Human-readable ratio e.g. '1 : 1.95 : 3.18'")
    total_kg: float = Field(..., description="Total batch weight per m³ (Kg)")


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    model_version: str
