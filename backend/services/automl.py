"""Scheduled, data-gated champion/challenger training by forecast horizon."""

import datetime
import logging

from backend.agent.tools.env_tools import EnvironmentalToolKit
from backend.database.connection import get_db
from backend.database.models import Station
from backend.ingestion.external_sources import _execute_logged
from backend.monitoring.freshness import INVALID_OBSERVATION_QUALITY

logger = logging.getLogger(__name__)
TRAINING_WINDOW_DAYS = 60
HORIZONS_HOURS = (24, 48, 72)


def _train_batch(db):
    stations = db.query(Station).filter(
        Station.active.is_(True),
        Station.station_type == "air_quality",
    ).order_by(Station.id).all()
    toolkit = EnvironmentalToolKit(db)
    outcomes = []
    promoted = []
    evaluated_horizons = 0
    end = datetime.datetime.utcnow()

    for station in stations:
        series = toolkit.repo.get_time_series(
            station.id,
            "PM25",
            end - datetime.timedelta(days=TRAINING_WINDOW_DAYS),
            end,
            aggregation="hour",
            exclude_quality_status=list(INVALID_OBSERVATION_QUALITY),
        )
        for horizon in HORIZONS_HOURS:
            result = toolkit.train_forecast_model(
                station.id,
                "PM25",
                horizon_hours=horizon,
                _series=series,
            )
            evaluated_horizons += 1
            metrics = result.get("metrics") or result.get("candidate_metrics") or {}
            outcomes.append({
                "station_id": station.id,
                "horizon_hours": horizon,
                "available_observations": result.get("available_observations", len(series)),
                "required_observations": result.get("required_observations"),
                "temporal_coverage_hours": result.get("temporal_coverage_hours"),
                "last_valid_observation": result.get("last_valid_observation"),
                "status": result.get("status"),
                "reason": result.get("reason"),
                "metrics": metrics,
                "next_evaluation": result.get("next_evaluation"),
            })
            if result.get("status") == "model_ready":
                promoted.append({"station_id": station.id, "horizon_hours": horizon})

    return len(promoted), {
        "candidate_stations": len(stations),
        "horizons_hours": list(HORIZONS_HOURS),
        "evaluated_horizons": evaluated_horizons,
        "models_promoted": promoted,
        "outcomes": outcomes,
        "selection_policy": (
            "Three non-overlapping recursive walk-forward windows per horizon; "
            "candidate must beat persistence and seasonal-naive baselines and the same-horizon champion. "
            "48 h and 72 h remain experimental."
        ),
    }


def run_auto_ml_job() -> dict:
    with get_db() as db:
        result = _execute_logged(db, "automl", lambda: _train_batch(db), decide=False)
        logger.info("Automated ML run status=%s records=%s", result["status"], result["records_count"])
        return result
