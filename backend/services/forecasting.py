"""Persist rolling station forecasts from horizon-matched approved models."""

import collections
import datetime
import json
import logging

from sqlalchemy.orm import Session

from backend.agent.tools.env_tools import EnvironmentalToolKit
from backend.database.connection import get_db
from backend.database.models import ForecastRun, Station
from backend.ingestion.external_sources import _execute_logged
from backend.services.short_term_forecasts import generate_short_horizon_forecasts

logger = logging.getLogger(__name__)
HORIZONS_HOURS = (24, 48, 72)


def _generate_forecasts(db: Session) -> tuple[int, dict]:
    stations = db.query(Station).filter(
        Station.active.is_(True),
        Station.station_type == "air_quality",
    ).order_by(Station.id).all()
    toolkit = EnvironmentalToolKit(db)
    status_counts = collections.Counter()
    available_horizons = 0
    generated_points = 0
    generated_at = datetime.datetime.utcnow()

    for station in stations:
        for horizon in HORIZONS_HOURS:
            try:
                result = toolkit.forecast_variable(station.id, "PM25", horizon_hours=horizon)
            except Exception as exc:
                logger.warning(
                    "Forecast generation failed station=%s horizon=%s error=%s",
                    station.id, horizon, type(exc).__name__,
                )
                db.rollback()
                result = {
                    "status": "processing_error",
                    "reason": f"Error de inferencia: {type(exc).__name__}",
                    "forecast": [],
                }

            horizon_points = result.get("forecast") or []
            status = result.get("status", "processing_error")
            reason = result.get("reason")
            if status == "available" and len(horizon_points) != horizon:
                status = "evaluation_failed"
                reason = f"El modelo devolvió {len(horizon_points)} de {horizon} horas validadas."
                horizon_points = []

            row = db.query(ForecastRun).filter(
                ForecastRun.station_id == station.id,
                ForecastRun.variable_id == "PM25",
                ForecastRun.horizon_hours == horizon,
            ).first()
            if row is None:
                row = ForecastRun(
                    station_id=station.id,
                    variable_id="PM25",
                    horizon_hours=horizon,
                )
                db.add(row)
            row.model_run_id = result.get("model_run_id")
            row.generated_at = generated_at
            row.status = status
            row.reason = reason
            row.metrics_json = json.dumps(result.get("metrics") or {}, ensure_ascii=False)
            row.forecast_json = json.dumps(horizon_points, ensure_ascii=False)
            status_counts[status] += 1
            if status == "available":
                available_horizons += 1
                generated_points += len(horizon_points)

    db.commit()
    return available_horizons, {
        "stations_evaluated": len(stations),
        "horizons_hours": list(HORIZONS_HOURS),
        "available_horizons": available_horizons,
        "prediction_points": generated_points,
        "statuses": dict(status_counts),
        "policy": (
            "Each forecast uses the latest approved PM2.5 model evaluated for that exact horizon. "
            "48 h and 72 h outputs remain experimental; calibrated uncertainty intervals are unavailable."
        ),
    }


def run_forecast_job() -> dict:
    """Scheduler entry point; one persisted row per active air station and horizon."""
    with get_db() as db:
        def run_all() -> tuple[int, dict]:
            short_term = generate_short_horizon_forecasts(db)
            model_horizons, model_details = _generate_forecasts(db)
            return model_horizons + short_term["station_horizons_available"], {
                **model_details,
                "short_term": short_term,
            }

        return _execute_logged(
            db,
            "model_forecasts",
            run_all,
            decide=False,
        )
