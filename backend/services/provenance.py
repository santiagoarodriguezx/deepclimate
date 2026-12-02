"""Explicit provenance descriptors for every value the API exposes.

Station observations are point measurements with a sensor timestamp. Gridded,
satellite and model products are never labelled as station observations; they
carry their own spatial/temporal resolution and quality status.
"""

from typing import Any

STATION_MEASUREMENT = "station_observation"
GRIDDED_MEASUREMENT = "gridded_model"
SATELLITE_MEASUREMENT = "satellite_product"


def station_provenance(
    source: str,
    observed_at: str | None,
    ingested_at: str | None,
    quality_status: str | None,
    quality_code: str | None,
    *,
    temporal_resolution: str = "timestamp publicado por la estación",
) -> dict[str, Any]:
    """Provenance block for a point observation from a physical station."""
    return {
        "measurement_type": STATION_MEASUREMENT,
        "source": source,
        "valid_at": observed_at,
        "ingested_at": ingested_at,
        "spatial_scale": "point",
        "spatial_resolution": "estación puntual",
        "temporal_resolution": temporal_resolution,
        "quality_status": quality_status,
        "quality_code": quality_code,
    }


def gridded_provenance(
    source: str,
    valid_at: str | None,
    fetched_at: str | None,
    spatial_resolution: str,
    temporal_resolution: str,
    quality_status: str | None,
    *,
    issued_at: str | None = None,
) -> dict[str, Any]:
    """Provenance block for a gridded model/reanalysis value (not an observation)."""
    return {
        "measurement_type": GRIDDED_MEASUREMENT,
        "source": source,
        "valid_at": valid_at,
        "issued_at": issued_at,
        "fetched_at": fetched_at,
        "spatial_scale": "gridded",
        "spatial_resolution": spatial_resolution,
        "temporal_resolution": temporal_resolution,
        "quality_status": quality_status,
    }
