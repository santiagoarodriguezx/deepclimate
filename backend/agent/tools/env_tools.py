"""
Jev Agent Environmental Tools.
Provides structured, validated tools for the Jev reasoning agent.
Directly executes SQL queries and ML algorithms without overwhelming the context with raw data.
"""

import datetime
import json
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from backend.database.repository import EnvironmentalRepository
from backend.database.models import JevDecisionRecord, ModelRun, RegionalDatum, Station
from backend.monitoring.freshness import FreshnessMonitor, INVALID_OBSERVATION_QUALITY, is_recent_observation
from backend.agent.decision import JevDecision, JevDecisionEngine, persist_decision
from backend.ml.anomalies.temporal import TemporalAnomalyDetector
from backend.ml.anomalies.spatial import SpatialAnomalyDetector
from backend.ml.forecasting.predictor import MODEL_PIPELINE_VERSION, EnvironmentalForecaster, series_fingerprint
from backend.ml.correlations.engine import CorrelationEngine
from backend.ml.clustering.station_clusters import StationClusterEngine
from backend.services.clustering import build_station_features
from backend.services.provenance import gridded_provenance, station_provenance
from backend.services.scheduler import build_scheduler_status
from backend.services.source_catalog import get_source_catalog


class EnvironmentalToolKit:
    def __init__(self, db: Session):
        self.db = db
        self.repo = EnvironmentalRepository(db)
        self.freshness = FreshnessMonitor(db)
        self.temporal_detector = TemporalAnomalyDetector()
        self.spatial_detector = SpatialAnomalyDetector()
        self.forecaster = EnvironmentalForecaster()
        self.correlation_engine = CorrelationEngine()
        self.clustering_engine = StationClusterEngine()

    def get_stations(
        self,
        municipality: Optional[str] = None,
        station_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List active SIATA monitoring stations filtered by municipality or station type."""
        stations = self.repo.get_stations(municipality=municipality, station_type=station_type)
        return [st.to_dict() for st in stations]

    def get_station(self, station_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve details and location for a specific station by its ID or code."""
        st = self.repo.get_station_by_id_or_code(station_id)
        return st.to_dict() if st else None

    def get_latest_observation(
        self,
        station_id: str,
        variable_id: str = "PM25"
    ) -> Dict[str, Any]:
        """
        Retrieves the latest observation for a station and variable,
        including data freshness lag and sensor status.
        """
        st = self.repo.get_station_by_id_or_code(station_id)
        if not st:
            return {"error": f"Station '{station_id}' not found."}

        obs = self.repo.get_latest_observation(st.id, variable_id)
        freshness_info = self.freshness.check_station_freshness(st.id, variable_id)

        if not obs:
            return {
                "station": st.name,
                "station_code": st.code,
                "variable": variable_id,
                "value": None,
                "freshness": freshness_info
            }

        return {
            "station": st.name,
            "station_code": st.code,
            "municipality": st.municipality,
            "variable": variable_id,
            "value": obs.value,
            "unit": obs.unit,
            "observed_at": obs.observed_at.isoformat(),
            "quality": obs.quality_status,
            "measurement_type": "station_observation",
            "provenance": station_provenance(
                source=obs.source,
                observed_at=obs.observed_at.isoformat(),
                ingested_at=obs.ingested_at.isoformat() if obs.ingested_at else None,
                quality_status=obs.quality_status,
                quality_code=obs.quality_code,
            ),
            "freshness": {
                "lag_seconds": freshness_info["lag_seconds"],
                "status": freshness_info["status"],
                "human_lag": freshness_info["human_lag"]
            }
        }

    def get_latest_by_variable(self, variable_id: str = "PM25") -> List[Dict[str, Any]]:
        """Returns the most recent observations for all active stations measuring a specific variable."""
        return self.repo.get_latest_by_variable(variable_id)

    def get_time_series(
        self,
        station_id: str,
        variable_id: str = "PM25",
        days: int = 7,
        aggregation: str = "hour"
    ) -> Dict[str, Any]:
        """
        Retrieves aggregated historical time series for charts and analysis.
        Aggregation: 'hour' or 'day' to avoid sending excessive raw records.
        """
        days = min(90, max(1, int(days)))
        now = datetime.datetime.utcnow()
        start = now - datetime.timedelta(days=days)
        points = self.repo.get_time_series(station_id, variable_id, start, now, aggregation=aggregation)
        return {
            "station_id": station_id,
            "variable_id": variable_id,
            "days": days,
            "aggregation": aggregation,
            "points_count": len(points),
            "measurement_type": "station_observation",
            "spatial_scale": "point",
            "provenance": {
                "measurement_type": "station_observation",
                "spatial_scale": "point",
                "spatial_resolution": "estación puntual",
                "temporal_resolution": "timestamp publicado por la estación, agregado a la ventana solicitada",
                "aggregation": aggregation,
            },
            "series": points
        }

    def compare_periods(
        self,
        station_id: str,
        variable_id: str = "PM25",
        days_window: int = 7
    ) -> Dict[str, Any]:
        """Compares the last N days against the preceding N days for trend evaluation."""
        now = datetime.datetime.utcnow()
        p2_end = now
        p2_start = now - datetime.timedelta(days=days_window)
        p1_end = p2_start
        p1_start = p2_start - datetime.timedelta(days=days_window)

        return self.repo.compare_periods(station_id, variable_id, p1_start, p1_end, p2_start, p2_end)

    def detect_anomalies(
        self,
        station_id: str,
        variable_id: str = "PM25",
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Executes Temporal Anomaly Detection (Isolation Forest, Robust MAD, Rolling Z-score)
        on a station's time series.
        """
        now = datetime.datetime.utcnow()
        start = now - datetime.timedelta(days=days)
        series = self.repo.get_time_series(station_id, variable_id, start, now, aggregation="hour")
        anomalies = self.temporal_detector.detect_anomalies(series, method="combined")
        return {
            "station_id": station_id,
            "variable_id": variable_id,
            "period_days": days,
            "points_evaluated": len(series),
            "status": "available" if len(series) >= 10 else "insufficient_data",
            "anomalies_detected_count": len(anomalies),
            "anomalies": anomalies[-10:]  # return most recent 10
        }

    def detect_spatial_anomalies(self, variable_id: str = "PM25") -> Dict[str, Any]:
        """
        Compares all stations currently measuring variable_id against their spatial neighbors
        to find geographic anomalies.
        """
        observations = [
            row for row in self.repo.get_latest_by_variable(variable_id)
            if is_recent_observation(row.get("observed_at"))
            and row.get("quality_status") not in INVALID_OBSERVATION_QUALITY
        ]
        anomalies = self.spatial_detector.detect_spatial_anomalies(observations)
        return {
            "variable_id": variable_id,
            "stations_evaluated": len(observations),
            "status": "available" if len(observations) >= 3 else "insufficient_data",
            "spatial_anomalies_count": len(anomalies),
            "anomalies": anomalies
        }

    def forecast_variable(
        self,
        station_id: str,
        variable_id: str = "PM25",
        horizon_hours: int = 24
    ) -> Dict[str, Any]:
        """Uses the latest persisted, temporally evaluated model; never invents a fallback forecast."""
        now = datetime.datetime.utcnow()
        station = self.repo.get_station_by_id_or_code(station_id)
        if not station:
            return {"status": "station_not_found", "station_id": station_id, "forecast": []}
        runs = self.repo.get_model_runs(station.id, variable_id, limit=1, horizon_hours=horizon_hours)
        if not runs:
            return {
                "status": "horizon_not_validated",
                "reason": f"No hay un modelo evaluado para el horizonte exacto de {horizon_hours} horas.",
                "station_id": station.id,
                "variable_id": variable_id,
                "horizon_hours": horizon_hours,
                "forecast": [],
            }
        start = now - datetime.timedelta(days=60)
        series = self.repo.get_time_series(
            station.id, variable_id, start, now, aggregation="hour",
            exclude_quality_status=list(INVALID_OBSERVATION_QUALITY),
        )
        fc = self.forecaster.forecast(series, runs[0].to_dict(include_artifact=True)["artifact"], horizon_hours)
        latest_timestamp = series[-1]["timestamp"] if series else None
        if fc.get("status") == "available" and not is_recent_observation(latest_timestamp):
            fc = {
                "status": "stale_data",
                "reason": "La última observación es demasiado antigua para generar un pronóstico actual.",
                "forecast": [],
            }
        fc["station_id"] = station.id
        fc["variable_id"] = variable_id
        fc["model_run_id"] = runs[0].id
        fc["model"] = runs[0].model_name
        fc["trained_at"] = runs[0].trained_at.isoformat()
        fc["metrics"] = runs[0].to_dict()["metrics"]
        fc["training_points"] = runs[0].training_points
        fc["generated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        return fc

    def get_training_eligibility(
        self,
        station_id: str,
        variable_id: str = "PM25",
        horizon_hours: int = 24,
    ) -> Dict[str, Any]:
        """Return horizon-specific data requirements without fitting a model."""
        station = self.repo.get_station_by_id_or_code(station_id)
        if not station:
            return {"status": "station_not_found", "station_id": station_id, "horizon_hours": horizon_hours}
        end = datetime.datetime.utcnow()
        series = self.repo.get_time_series(
            station.id,
            variable_id,
            end - datetime.timedelta(days=60),
            end,
            aggregation="hour",
            exclude_quality_status=list(INVALID_OBSERVATION_QUALITY),
        )
        return {
            "station_id": station.id,
            "variable_id": variable_id,
            **self.forecaster.diagnose_training(series, horizon_hours),
        }

    def train_forecast_model(
        self,
        station_id: str,
        variable_id: str = "PM25",
        horizon_hours: int = 24,
        *,
        _series: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        station = self.repo.get_station_by_id_or_code(station_id)
        if not station:
            return {"status": "station_not_found", "station_id": station_id}
        end = datetime.datetime.utcnow()
        series = _series if _series is not None else self.repo.get_time_series(
            station.id, variable_id, end - datetime.timedelta(days=60), end,
            aggregation="hour", exclude_quality_status=list(INVALID_OBSERVATION_QUALITY),
        )
        subject = f"{station.id}:{variable_id}:{horizon_hours}h"
        eligibility = self.forecaster.diagnose_training(series, horizon_hours)
        fingerprint = series_fingerprint(series) if eligibility.get("status") == "training_pending" else None
        previous_decision = self.db.query(JevDecisionRecord).filter(
            JevDecisionRecord.action == "promote_model",
            JevDecisionRecord.subject == subject,
        ).order_by(JevDecisionRecord.created_at.desc(), JevDecisionRecord.id.desc()).first() if fingerprint else None
        if previous_decision and previous_decision.metadata_json:
            previous_evidence = json.loads(previous_decision.metadata_json)
            if (
                previous_evidence.get("training_data_fingerprint") == fingerprint
                and previous_evidence.get("model_pipeline_version") == MODEL_PIPELINE_VERSION
            ):
                return {
                    **eligibility,
                    "status": "skipped_unchanged_data",
                    "reason": "La serie horaria y el pipeline son iguales a la última evaluación registrada.",
                    "station_id": station.id,
                    "variable_id": variable_id,
                    "horizon_hours": horizon_hours,
                    "previously_promoted": previous_decision.allowed,
                    "previous_evaluation_status": previous_evidence.get("evaluation_status"),
                }

        result = eligibility if eligibility.get("status") != "training_pending" else self.forecaster.train(
            series, horizon_hours=horizon_hours,
        )
        if result["status"] != "trained":
            decision = JevDecisionEngine().decide_model_candidate(
                subject, dataset_ready=False, mae=None, baseline_mae=None,
            )
            decision.evidence.update({
                "horizon_hours": horizon_hours,
                "status": result.get("status"),
                "available_observations": result.get("available_observations", 0),
                "required_observations": result.get("required_observations", 0),
                "temporal_coverage_hours": result.get("temporal_coverage_hours", 0),
                "last_valid_observation": result.get("last_valid_observation"),
                "invalid_timestamp_count": result.get("invalid_timestamp_count", 0),
                "next_evaluation": result.get("next_evaluation"),
                "training_data_fingerprint": fingerprint,
                "model_pipeline_version": MODEL_PIPELINE_VERSION,
                "evaluation_status": result.get("status"),
            })
            decision.reason = result.get("reason") or "La serie no cumple los requisitos temporales de evaluación."
            persist_decision(self.db, decision)
            self.db.commit()
            result.update({"station_id": station.id, "variable_id": variable_id, "horizon_hours": horizon_hours})
            return result

        runs = self.repo.get_model_runs(station.id, variable_id, limit=100, horizon_hours=horizon_hours)
        champion_errors = [
            metrics["mae"]
            for run in runs
            if isinstance((metrics := run.to_dict().get("metrics")), dict)
            and isinstance(metrics.get("mae"), (int, float))
        ]
        champion_mae = min(champion_errors) if champion_errors else None
        metrics = result["metrics"]
        decision = JevDecisionEngine().decide_model_candidate(
            subject,
            dataset_ready=True,
            mae=metrics.get("mae"),
            baseline_mae=metrics.get("baseline_mae"),
            champion_mae=champion_mae,
        )
        decision.evidence.update({
            "horizon_hours": horizon_hours,
            "available_observations": result.get("available_observations", 0),
            "required_observations": result.get("required_observations", 0),
            "temporal_coverage_hours": result.get("temporal_coverage_hours", 0),
            "last_valid_observation": result.get("last_valid_observation"),
            "validation_folds": result.get("validation_folds", 0),
            "persistence_mae": metrics.get("persistence_mae"),
            "seasonal_naive_mae": metrics.get("seasonal_naive_mae"),
            "training_data_fingerprint": fingerprint,
            "model_pipeline_version": MODEL_PIPELINE_VERSION,
            "evaluation_status": "promoted" if decision.allowed else "rejected",
        })
        persist_decision(self.db, decision)
        if not decision.allowed:
            self.db.commit()
            status = "baseline_not_beaten" if metrics.get("mae", float("inf")) >= metrics.get("baseline_mae", float("inf")) else "candidate_rejected"
            return {
                **result,
                "status": status,
                "reason": decision.reason,
                "station_id": station.id,
                "variable_id": variable_id,
                "horizon_hours": horizon_hours,
                "candidate_metrics": metrics,
                "champion_mae": champion_mae,
            }
        run = self.repo.record_model_run({
            "model_name": result["model"],
            "station_id": station.id,
            "variable_id": variable_id,
            "horizon_hours": horizon_hours,
            "trained_at": datetime.datetime.fromisoformat(result["trained_at"]),
            "training_points": result["training_points"],
            "validation_points": result["validation_points"],
            "train_start": datetime.datetime.fromisoformat(result["train_start"]),
            "train_end": datetime.datetime.fromisoformat(result["train_end"]),
            "metrics": result["metrics"],
            "artifact": result["artifact"],
        })
        return {**run.to_dict(), "status": "model_ready"}

    def find_correlations(
        self,
        station_id: str,
        var_a: str = "rain",
        var_b: str = "PM25",
        days: int = 14
    ) -> Dict[str, Any]:
        """Finds Pearson and Spearman correlation between two variables (e.g. rain vs PM2.5)."""
        days = min(90, max(1, int(days)))
        now = datetime.datetime.utcnow()
        start = now - datetime.timedelta(days=days)
        unreliable = list(INVALID_OBSERVATION_QUALITY)
        s_a = self.repo.get_time_series(
            station_id, var_a, start, now, aggregation="hour", exclude_quality_status=unreliable
        )
        s_b = self.repo.get_time_series(
            station_id, var_b, start, now, aggregation="hour", exclude_quality_status=unreliable
        )
        return self.correlation_engine.calculate_correlation(s_a, s_b, name_a=var_a, name_b=var_b)

    def get_data_freshness(self, variable_id: str = "PM25") -> Dict[str, Any]:
        """Returns the valley-wide freshness report."""
        return self.freshness.get_valley_freshness_report(variable_id)

    def get_active_events(self) -> List[Dict[str, Any]]:
        """Returns current verified environmental events and alerts detected by the engine."""
        events = self.repo.get_active_events()
        return [e.to_dict() for e in events]

    def get_sources(self) -> Dict[str, Any]:
        """Return source health without exposing raw connector error payloads."""
        catalog = get_source_catalog(self.db)
        fields = (
            "id", "name", "category", "integration", "status", "update_frequency",
            "records_stored", "latest_valid_time", "latency", "limitation",
        )
        return {
            "checked_at": catalog.get("checked_at"),
            "sources": [
                {key: source[key] for key in fields if key in source}
                for source in catalog.get("sources", [])
            ],
        }

    def get_worker_status(self) -> Dict[str, Any]:
        """Return operational state without forwarding raw run error messages to Jev."""
        snapshot = build_scheduler_status(self.db)
        workers = []
        for worker in snapshot.get("workers", []):
            last_run = worker.get("last_run") or {}
            lease = worker.get("lease") or {}
            process = worker.get("process") or {}
            workers.append({
                "source_id": worker.get("source_id"),
                "interval_seconds": worker.get("interval_seconds"),
                "active_lease": worker.get("active_lease", False),
                "lease_until": lease.get("locked_until"),
                "process_status": process.get("status"),
                "last_run_status": last_run.get("status"),
                "last_run_at": last_run.get("finished_at"),
                "last_records_count": last_run.get("records_count"),
            })
        return {
            "generated_at": snapshot.get("generated_at"),
            "embedded_workers": snapshot.get("embedded_workers", False),
            "workers": workers,
        }

    def get_model_registry(self, limit: int = 30) -> Dict[str, Any]:
        """Return recent registered model metadata and validation metrics, without artifacts."""
        limit = min(50, max(1, int(limit)))
        rows = self.db.query(ModelRun, Station).outerjoin(
            Station, Station.id == ModelRun.station_id,
        ).order_by(ModelRun.trained_at.desc(), ModelRun.id.desc()).limit(limit).all()
        models = []
        for run, station in rows:
            item = run.to_dict()
            item["station_name"] = station.name if station else None
            item["municipality"] = station.municipality if station else None
            models.append(item)
        return {
            "status": "available" if models else "insufficient_data",
            "count": len(models),
            "models": models,
        }

    def get_station_clusters(self) -> Dict[str, Any]:
        """Return compact exploratory cluster summaries for analytical questions."""
        features, data_diagnostics = build_station_features(self.db)
        result = self.clustering_engine.cluster_stations(features)
        groups = [
            {
                "cluster_id": group["cluster_id"],
                "label": group["label"],
                "station_count": group["station_count"],
                "avg_pm25": group["avg_pm25"],
                "feature_means": group["feature_means"],
            }
            for group in result.get("clusters", [])
        ]
        return {
            "status": result.get("status"),
            "reason": result.get("reason"),
            "n_clusters": result.get("n_clusters", 0),
            "clusters": groups,
            "diagnostics": result.get("diagnostics", {}),
            "data_diagnostics": {
                key: data_diagnostics[key]
                for key in ("window_days", "minimum_hourly_points", "active_stations", "eligible_stations")
                if key in data_diagnostics
            },
        }

    def get_regional_forecast(self, variable_id: str = "rain_probability", hours: int = 24) -> Dict[str, Any]:
        """Return stored Open-Meteo forecasts with their model-vintage provenance."""
        hours = min(72, max(1, int(hours)))
        now = datetime.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
        rows = self.db.query(RegionalDatum).filter(
            RegionalDatum.source_id == "open_meteo",
            RegionalDatum.record_type == "forecast",
            RegionalDatum.variable_id == variable_id,
            RegionalDatum.valid_at >= now,
            RegionalDatum.valid_at <= now + datetime.timedelta(hours=hours),
        ).order_by(RegionalDatum.valid_at, RegionalDatum.issued_at.desc()).limit(hours * 24).all()
        latest_by_time = {}
        for row in rows:
            latest_by_time.setdefault(row.valid_at, row)
        points = [latest_by_time[stamp] for stamp in sorted(latest_by_time)]
        if not points:
            return {
                "status": "unavailable",
                "reason": "Open-Meteo aún no tiene pronósticos guardados para esta variable.",
                "source_id": "open_meteo",
                "variable_id": variable_id,
                "forecast": [],
            }
        first = points[0]
        return {
            "status": "available",
            "source_id": "open_meteo",
            "source_name": "Open-Meteo Best Match",
            "variable_id": variable_id,
            "unit": first.unit,
            "latitude": first.latitude,
            "longitude": first.longitude,
            "spatial_resolution": first.spatial_resolution,
            "temporal_resolution": first.temporal_resolution,
            "measurement_type": "gridded_model",
            "provenance": gridded_provenance(
                source="open_meteo",
                valid_at=points[0].valid_at.isoformat(),
                fetched_at=first.fetched_at.isoformat() if first.fetched_at else None,
                spatial_resolution=first.spatial_resolution,
                temporal_resolution=first.temporal_resolution,
                quality_status=first.quality_status,
                issued_at=first.issued_at.isoformat() if first.issued_at else None,
            ),
            "generated_at": max((row.issued_at for row in points if row.issued_at), default=None).isoformat()
            if any(row.issued_at for row in points) else None,
            "forecast": [{"timestamp": row.valid_at.isoformat(), "value": row.value} for row in points],
        }

    def get_regional_history(self, variable_id: str = "rain", days: int = 7) -> Dict[str, Any]:
        """Return NASA POWER's daily regional analysis without presenting it as a station series."""
        days = min(90, max(1, int(days)))
        now = datetime.datetime.utcnow()
        rows = self.db.query(RegionalDatum).filter(
            RegionalDatum.source_id == "nasa_power",
            RegionalDatum.record_type == "regional_analysis",
            RegionalDatum.variable_id == variable_id,
            RegionalDatum.valid_at >= now - datetime.timedelta(days=days),
            RegionalDatum.valid_at <= now,
        ).order_by(RegionalDatum.valid_at).all()
        if not rows:
            return {
                "status": "unavailable",
                "reason": "NASA POWER aún no tiene valores regionales guardados para esta variable.",
                "source_id": "nasa_power",
                "variable_id": variable_id,
                "series": [],
            }
        return {
            "status": "available",
            "source_id": "nasa_power",
            "source_name": "NASA POWER · análisis meteorológico regional",
            "variable_id": variable_id,
            "unit": rows[0].unit,
            "spatial_resolution": rows[0].spatial_resolution,
            "temporal_resolution": rows[0].temporal_resolution,
            "measurement_type": "gridded_model",
            "provenance": gridded_provenance(
                source="nasa_power",
                valid_at=rows[-1].valid_at.isoformat(),
                fetched_at=max(row.fetched_at for row in rows).isoformat(),
                spatial_resolution=rows[0].spatial_resolution,
                temporal_resolution=rows[0].temporal_resolution,
                quality_status=rows[0].quality_status,
            ),
            "latest_fetch_at": max(row.fetched_at for row in rows).isoformat(),
            "series": [{"timestamp": row.valid_at.isoformat(), "value": row.value} for row in rows],
        }
