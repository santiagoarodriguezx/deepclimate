"""Cheap, explicitly experimental PM2.5 nowcasts from recent SIATA observations."""

import bisect
import datetime
import json
import math
import statistics

from sqlalchemy.orm import Session

from backend.database.models import Observation, ShortHorizonForecast, Station
from backend.monitoring.freshness import INVALID_OBSERVATION_QUALITY

HORIZONS_MINUTES = (15, 30, 60, 180, 360, 720, 1440)
HISTORY_DAYS = 14
MAX_HISTORY_POINTS = 1000
CURRENT_MAX_AGE_HOURS = 3
MODEL_VERSION = "1.0.0"


def _estimate(rows: list[dict], horizon_minutes: int) -> dict:
    """Damped linear trend, with persistence retained as a comparison baseline."""
    latest = rows[-1]
    recent = [row for row in rows if latest["timestamp"] - row["timestamp"] <= datetime.timedelta(hours=3)][-12:]
    hours = horizon_minutes / 60
    values = [row["value"] for row in recent]
    persistence = max(0.0, latest["value"])
    slope = 0.0
    method = "persistence_baseline_v1"

    if len(recent) >= 3:
        x = [(row["timestamp"] - latest["timestamp"]).total_seconds() / 3600 for row in recent]
        x_mean = statistics.fmean(x)
        y_mean = statistics.fmean(values)
        denominator = sum((value - x_mean) ** 2 for value in x)
        intercept = y_mean
        if denominator > 0:
            slope = sum((xv - x_mean) * (yv - y_mean) for xv, yv in zip(x, values)) / denominator
            intercept = y_mean - slope * x_mean
            recent_spread = max(0.5, statistics.pstdev(values))
            damped_delta = slope * hours * math.exp(-hours / 4)
            damped_delta = max(-2 * recent_spread, min(2 * recent_spread, damped_delta))
            method = "damped_linear_trend_v1"
        else:
            damped_delta = 0.0
    else:
        damped_delta = 0.0

    prediction = max(0.0, persistence + damped_delta)
    if len(recent) >= 3 and len(values) > 2:
        x_values = [
            (row["timestamp"] - latest["timestamp"]).total_seconds() / 3600 for row in recent
        ]
        residuals = [value - (intercept + slope * x) for value, x in zip(values, x_values)]
        sigma = max(0.5, math.sqrt(statistics.fmean([error * error for error in residuals])))
    else:
        sigma = max(1.0, statistics.pstdev(values)) if len(values) > 1 else max(1.0, persistence * 0.15)

    uncertainty = 1.96 * sigma * math.sqrt(max(hours, 0.25))
    return {
        "prediction": prediction,
        "persistence_prediction": persistence,
        "sigma": sigma,
        "lower": max(0.0, prediction - uncertainty),
        "upper": prediction + uncertainty,
        "model_name": method,
        "slope_per_hour": slope,
        "recent_points": len(recent),
    }


def _walk_forward_evaluation(rows: list[dict], horizon_minutes: int) -> dict:
    """Compare trend with persistence using only readings available at each origin."""
    if len(rows) < 3:
        return {"samples": 0, "mae": None, "persistence_mae": None, "beats_persistence": None}

    timestamps = [row["timestamp"] for row in rows]
    horizon = datetime.timedelta(minutes=horizon_minutes)
    tolerance = datetime.timedelta(minutes=max(10, horizon_minutes * 0.25))
    errors, persistence_errors = [], []

    # Cap the CPU work on dense feeds while spreading evaluation over the stored period.
    stride = max(1, (len(rows) - 1) // 500)
    for target_index in range(1, len(rows), stride):
        target = rows[target_index]
        origin_index = bisect.bisect_right(timestamps, target["timestamp"] - horizon, 0, target_index) - 1
        if origin_index < 0:
            continue
        origin = rows[origin_index]
        actual_lead = target["timestamp"] - origin["timestamp"]
        if abs(actual_lead - horizon) > tolerance:
            continue
        history = rows[max(0, origin_index - 11):origin_index + 1]
        prediction = _estimate(history, horizon_minutes)["prediction"]
        errors.append(abs(target["value"] - prediction))
        persistence_errors.append(abs(target["value"] - max(0.0, origin["value"])))

    if not errors:
        return {"samples": 0, "mae": None, "persistence_mae": None, "beats_persistence": None}
    mae = statistics.fmean(errors)
    persistence_mae = statistics.fmean(persistence_errors)
    return {
        "samples": len(errors),
        "mae": round(mae, 3),
        "persistence_mae": round(persistence_mae, 3),
        "improvement_over_persistence_pct": round((persistence_mae - mae) / persistence_mae * 100, 2) if persistence_mae else None,
        "beats_persistence": mae < persistence_mae,
    }


def _station_history(db: Session, station_id: str, now: datetime.datetime) -> list[dict]:
    cutoff = now - datetime.timedelta(days=HISTORY_DAYS)
    records = db.query(Observation).filter(
        Observation.station_id == station_id,
        Observation.variable_id == "PM25",
        Observation.observed_at >= cutoff,
        Observation.quality_status.notin_(INVALID_OBSERVATION_QUALITY),
    ).order_by(Observation.observed_at.desc()).limit(MAX_HISTORY_POINTS).all()
    records.reverse()
    return [{"timestamp": row.observed_at, "value": float(row.value)} for row in records]


def generate_short_horizon_forecasts(db: Session, now: datetime.datetime | None = None) -> dict:
    """Refresh one persisted latest forecast per station/horizon; never runs from a read route."""
    now = now or datetime.datetime.utcnow()
    stations = db.query(Station).filter(
        Station.active.is_(True), Station.station_type == "air_quality",
    ).order_by(Station.id).all()
    available = 0
    horizon_counts = {str(horizon): 0 for horizon in HORIZONS_MINUTES}

    for station in stations:
        rows = _station_history(db, station.id, now)
        if not rows or now - rows[-1]["timestamp"] > datetime.timedelta(hours=CURRENT_MAX_AGE_HOURS):
            if not rows:
                continue
            for horizon in HORIZONS_MINUTES:
                forecast = db.query(ShortHorizonForecast).filter(
                    ShortHorizonForecast.station_id == station.id,
                    ShortHorizonForecast.variable_id == "PM25",
                    ShortHorizonForecast.horizon_minutes == horizon,
                ).first()
                if forecast is not None:
                    forecast.generated_at = now
                    forecast.status = "collecting"
                    forecast.model_name = "awaiting_fresh_observations_v1"
                    forecast.prediction = None
                    forecast.persistence_prediction = None
                    forecast.lower = None
                    forecast.upper = None
                    forecast.quality_score = None
                    forecast.metrics_json = "{}"
                    forecast.reason = "El último registro PM2.5 supera la ventana máxima de 3 horas; esperando una observación reciente."
            continue

        latest = rows[-1]
        lag_hours = max(0.0, (now - latest["timestamp"]).total_seconds() / 3600)
        freshness_score = max(0.15, 1 - lag_hours / CURRENT_MAX_AGE_HOURS)
        for horizon in HORIZONS_MINUTES:
            result = _estimate(rows, horizon)
            quality_score = 100 * freshness_score * min(1.0, result["recent_points"] / 6) * math.exp(-(horizon / 60) / 36)
            evaluation = _walk_forward_evaluation(rows, horizon)
            payload = {
                "evaluation": evaluation,
                "uncertainty_method": "Heuristic interval from recent fit residuals; not calibrated probabilistic coverage.",
                "quality_score_definition": "Heuristic 0–100 score from freshness, recent sample count, and lead time; not a probability.",
                "recent_points": result["recent_points"],
                "slope_per_hour": round(result["slope_per_hour"], 4),
                "sigma": round(result["sigma"], 3),
            }
            forecast = db.query(ShortHorizonForecast).filter(
                ShortHorizonForecast.station_id == station.id,
                ShortHorizonForecast.variable_id == "PM25",
                ShortHorizonForecast.horizon_minutes == horizon,
            ).first()
            if forecast is None:
                forecast = ShortHorizonForecast(
                    station_id=station.id,
                    variable_id="PM25",
                    horizon_minutes=horizon,
                )
                db.add(forecast)
            forecast.generated_at = now
            forecast.valid_at = latest["timestamp"] + datetime.timedelta(minutes=horizon)
            forecast.source_observation_at = latest["timestamp"]
            forecast.status = "available"
            forecast.model_name = result["model_name"]
            forecast.model_version = MODEL_VERSION
            forecast.prediction = round(result["prediction"], 3)
            forecast.persistence_prediction = round(result["persistence_prediction"], 3)
            forecast.lower = round(result["lower"], 3)
            forecast.upper = round(result["upper"], 3)
            forecast.quality_score = round(quality_score, 1)
            forecast.metrics_json = json.dumps(payload, ensure_ascii=False)
            forecast.reason = "Pronóstico experimental de corto plazo basado solo en observaciones SIATA; contrastado con persistencia cuando hay pares temporales suficientes."
            available += 1
            horizon_counts[str(horizon)] += 1

    db.commit()
    return {
        "stations_evaluated": len(stations),
        "station_horizons_available": available,
        "horizons_minutes": list(HORIZONS_MINUTES),
        "available_by_horizon": horizon_counts,
        "model_policy": "Damped linear trend with persistence fallback; temporal walk-forward comparison; no GPU dependencies.",
        "status": "success" if available else "collecting",
    }
