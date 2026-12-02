"""Build station-level temporal features for exploratory PM2.5 clustering."""

import datetime
import math
import statistics

from backend.database.models import Observation, Station
from backend.monitoring.freshness import INVALID_OBSERVATION_QUALITY

WINDOW_DAYS = 7
MIN_HOURLY_POINTS = 48


def build_station_features(db, now: datetime.datetime | None = None) -> tuple[list[dict], dict]:
    now = now or datetime.datetime.utcnow()
    cutoff = now - datetime.timedelta(days=WINDOW_DAYS)
    active_station_ids = {
        row[0] for row in db.query(Station.id).filter(
            Station.active.is_(True), Station.station_type == "air_quality",
        ).all()
    }
    rows = db.query(Observation, Station).join(
        Station, Station.id == Observation.station_id,
    ).filter(
        Station.active.is_(True),
        Station.station_type == "air_quality",
        Observation.variable_id == "PM25",
        Observation.observed_at >= cutoff,
        Observation.quality_status.notin_(INVALID_OBSERVATION_QUALITY),
    ).order_by(Observation.station_id, Observation.observed_at).all()

    grouped: dict[str, dict] = {}
    for observation, station in rows:
        if not math.isfinite(observation.value):
            continue
        bucket = observation.observed_at.replace(minute=0, second=0, microsecond=0)
        group = grouped.setdefault(station.id, {"station": station, "buckets": {}})
        group["buckets"].setdefault(bucket, []).append(float(observation.value))

    features = []
    excluded = []
    for station_id, group in grouped.items():
        hourly = [
            (timestamp, statistics.fmean(values))
            for timestamp, values in sorted(group["buckets"].items())
        ]
        if len(hourly) < MIN_HOURLY_POINTS:
            excluded.append({"station_id": station_id, "reason": "insufficient_hourly_coverage", "hourly_points": len(hourly)})
            continue

        values = [value for _timestamp, value in hourly]
        morning = [value for timestamp, value in hourly if (timestamp.hour - 5) % 24 in range(6, 11)]
        evening = [value for timestamp, value in hourly if (timestamp.hour - 5) % 24 in range(16, 21)]
        if len(morning) < 3 or len(evening) < 3:
            excluded.append({"station_id": station_id, "reason": "insufficient_diurnal_coverage", "hourly_points": len(hourly)})
            continue

        station = group["station"]
        ordered_values = sorted(values)
        features.append({
            "station_id": station.id,
            "station_name": station.name,
            "municipality": station.municipality,
            "current_pm25": round(values[-1], 3),
            "mean_pm25": statistics.fmean(values),
            "std_pm25": statistics.pstdev(values),
            "p95_pm25": float(statistics.quantiles(ordered_values, n=100, method="inclusive")[94]),
            "morning_mean_pm25": statistics.fmean(morning),
            "evening_mean_pm25": statistics.fmean(evening),
            "altitude_m": station.altitude,
            "hourly_points": len(hourly),
            "window_days": WINDOW_DAYS,
            "measurement_type": "station_observation",
        })

    return features, {
        "window_days": WINDOW_DAYS,
        "minimum_hourly_points": MIN_HOURLY_POINTS,
        "active_stations": len(active_station_ids),
        "stations_with_observations": len(grouped),
        "eligible_stations": len(features),
        "excluded_stations": excluded + [
            {"station_id": station_id, "reason": "no_valid_observations", "hourly_points": 0}
            for station_id in sorted(active_station_ids - set(grouped))
        ],
        "temporal_resolution": "hourly bucket mean",
        "quality_filter": "excludes invalid observation quality statuses",
    }
