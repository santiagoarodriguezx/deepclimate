"""
FastAPI Routes for SIATA Intelligence.
Exposes clean REST APIs for Frontend, Agent, ML models, and Observability.
"""

import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database.connection import get_db_session
from backend.database.repository import EnvironmentalRepository
from backend.database.models import ForecastRun, JevDecisionRecord, RegionalDatum, Station
from backend.agent.decision import JevDecisionEngine
from backend.monitoring.freshness import FreshnessMonitor, INVALID_OBSERVATION_QUALITY, is_recent_observation
from backend.agent.jev import JevAgent
from backend.agent.tools.env_tools import EnvironmentalToolKit
from backend.services.dashboard import build_dashboard_snapshot
from backend.services.clustering import build_station_features
from backend.services.scheduler import build_scheduler_status
from backend.services.source_catalog import get_source_catalog
from backend.services.gibs import get_gibs_layers
from backend.services.provenance import gridded_provenance
from backend.api.security import require_agent_access

router = APIRouter(prefix="/api")


# Request/Response schemas
class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1200)


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db_session)):
    """Read-only snapshot for the continuously refreshed unified interface."""
    return build_dashboard_snapshot(db)


@router.get("/stations")
def get_stations(
    municipality: Optional[str] = Query(None, description="Filtrar por municipio (e.g. Itagüí, Medellín)"),
    station_type: Optional[str] = Query(None, description="air_quality o meteorology"),
    db: Session = Depends(get_db_session)
):
    repo = EnvironmentalRepository(db)
    stations = repo.get_stations(municipality=municipality, station_type=station_type)
    return [s.to_dict() for s in stations]


@router.get("/stations/{station_id}")
def get_station_detail(station_id: str, db: Session = Depends(get_db_session)):
    repo = EnvironmentalRepository(db)
    st = repo.get_station_by_id_or_code(station_id)
    if not st:
        raise HTTPException(status_code=404, detail="Estación no encontrada.")
    return st.to_dict()


@router.get("/observations/latest")
def get_latest_observations(
    variable_id: str = Query("PM25", description="Variable canonical (PM25, PM10, temperature, rain, etc.)"),
    db: Session = Depends(get_db_session)
):
    repo = EnvironmentalRepository(db)
    return repo.get_latest_by_variable(variable_id)


@router.get("/observations/timeseries")
def get_timeseries(
    station_id: str = Query(..., description="ID o código de estación"),
    variable_id: str = Query("PM25", description="Variable canonical"),
    days: int = Query(7, ge=1, le=60),
    aggregation: str = Query("hour", pattern="^(raw|hour|day)$"),
    db: Session = Depends(get_db_session)
):
    toolkit = EnvironmentalToolKit(db)
    return toolkit.get_time_series(station_id=station_id, variable_id=variable_id, days=days, aggregation=aggregation)


@router.get("/freshness")
def get_freshness_report(
    variable_id: str = Query("PM25"),
    db: Session = Depends(get_db_session)
):
    monitor = FreshnessMonitor(db)
    return monitor.get_valley_freshness_report(variable_id=variable_id)


@router.get("/events")
def get_active_events(db: Session = Depends(get_db_session)):
    repo = EnvironmentalRepository(db)
    events = repo.get_active_events()
    return [e.to_dict() for e in events]


@router.get("/sources")
def get_sources(db: Session = Depends(get_db_session)):
    """Verified source registry with latest persisted health and connector runs."""
    return get_source_catalog(db)


@router.get("/sources/gibs")
def get_gibs_source_layers():
    """Return current NASA GIBS layer time dimensions and tile matrix contracts."""
    try:
        return get_gibs_layers()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"NASA GIBS no está disponible: {type(exc).__name__}.") from exc


@router.get("/sources/data")
def get_regional_source_data(
    source_id: str = Query(..., pattern="^(open_meteo|nasa_power)$"),
    variable_id: str = Query(..., min_length=1, max_length=64),
    record_type: str = Query(..., pattern="^(forecast|regional_analysis)$"),
    hours: int = Query(72, ge=1, le=8760),
    limit: int = Query(1000, ge=1, le=5000),
    db: Session = Depends(get_db_session),
):
    now = datetime.datetime.utcnow()
    query = db.query(RegionalDatum).filter(
        RegionalDatum.source_id == source_id,
        RegionalDatum.variable_id == variable_id,
        RegionalDatum.record_type == record_type,
        RegionalDatum.valid_at >= now - datetime.timedelta(hours=hours),
    ).order_by(RegionalDatum.valid_at, RegionalDatum.issued_at.desc()).limit(limit)
    rows = query.all()
    data = []
    for row in rows:
        item = row.to_dict()
        item["measurement_type"] = "gridded_model"
        data.append(item)
    first = rows[0] if rows else None
    return {
        "source_id": source_id,
        "variable_id": variable_id,
        "record_type": record_type,
        "measurement_type": "gridded_model",
        "records_count": len(rows),
        "provenance": gridded_provenance(
            source=source_id,
            valid_at=first.valid_at.isoformat() if first else None,
            fetched_at=first.fetched_at.isoformat() if first and first.fetched_at else None,
            spatial_resolution=first.spatial_resolution if first else "no disponible",
            temporal_resolution=first.temporal_resolution if first else "no disponible",
            quality_status=first.quality_status if first else None,
            issued_at=first.issued_at.isoformat() if first and first.issued_at else None,
        ),
        "data": data,
    }


@router.get("/regional/forecast")
def get_regional_forecast(
    variable_id: str = Query("rain_probability", min_length=1, max_length=64),
    hours: int = Query(24, ge=1, le=72),
    db: Session = Depends(get_db_session),
):
    return EnvironmentalToolKit(db).get_regional_forecast(variable_id=variable_id, hours=hours)


@router.get("/regional/history")
def get_regional_history(
    variable_id: str = Query("rain", min_length=1, max_length=64),
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db_session),
):
    return EnvironmentalToolKit(db).get_regional_history(variable_id=variable_id, days=days)


@router.get("/jev/decisions")
def get_jev_decisions(limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db_session)):
    rows = db.query(JevDecisionRecord).order_by(JevDecisionRecord.created_at.desc(), JevDecisionRecord.id.desc()).limit(limit).all()
    return {
        "engine": "jev_deterministic_v1",
        "external_provider": JevDecisionEngine.provider_status(),
        "decisions": [row.to_dict() for row in rows],
    }


@router.get("/ml/anomalies")
def get_anomalies(
    station_id: Optional[str] = Query(None, description="Estación para anomalía temporal"),
    variable_id: str = Query("PM25"),
    spatial: bool = Query(False, description="True para anomalías espaciales del valle"),
    db: Session = Depends(get_db_session)
):
    toolkit = EnvironmentalToolKit(db)
    if spatial or not station_id:
        return toolkit.detect_spatial_anomalies(variable_id=variable_id)
    return toolkit.detect_anomalies(station_id=station_id, variable_id=variable_id)


@router.get("/ml/models")
def get_model_runs(
    station_id: str = Query(..., min_length=1, max_length=64),
    variable_id: str = Query("PM25", min_length=1, max_length=32),
    horizon_hours: Optional[int] = Query(None, ge=1, le=72),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db_session),
):
    repo = EnvironmentalRepository(db)
    station = repo.get_station_by_id_or_code(station_id)
    if not station:
        raise HTTPException(status_code=404, detail="Estación no encontrada.")
    return [run.to_dict() for run in repo.get_model_runs(station.id, variable_id, limit, horizon_hours)]


@router.get("/ml/training-eligibility")
def get_training_eligibility(
    station_id: str = Query(..., min_length=1, max_length=64),
    variable_id: str = Query("PM25", min_length=1, max_length=32),
    horizon_hours: int = Query(24, ge=1, le=72),
    db: Session = Depends(get_db_session),
):
    """Read-only, horizon-specific dataset eligibility; does not train or promote."""
    result = EnvironmentalToolKit(db).get_training_eligibility(station_id, variable_id, horizon_hours)
    if result["status"] == "station_not_found":
        raise HTTPException(status_code=404, detail="Estación no encontrada.")
    return result


@router.get("/ml/forecasts")
def get_automatic_forecasts(
    station_id: Optional[str] = Query(None, min_length=1, max_length=64),
    variable_id: str = Query("PM25", min_length=1, max_length=32),
    limit: int = Query(500, ge=1, le=1000),
    db: Session = Depends(get_db_session),
):
    query = db.query(ForecastRun).join(Station, Station.id == ForecastRun.station_id).filter(
        Station.active.is_(True),
        ForecastRun.variable_id == variable_id,
    )
    if station_id:
        query = query.filter(ForecastRun.station_id == station_id)
    rows = query.order_by(Station.municipality, Station.name, ForecastRun.horizon_hours).limit(limit).all()
    latest = max((row.generated_at for row in rows if row.generated_at), default=None)
    return {
        "count": len(rows),
        "generated_at": latest.isoformat() if latest else None,
        "forecasts": [row.to_dict() for row in rows],
    }


@router.get("/ml/correlations")
def get_correlations(
    station_id: str = Query("MED-PJIC"),
    var_a: str = Query("rain"),
    var_b: str = Query("PM25"),
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db_session)
):
    toolkit = EnvironmentalToolKit(db)
    return toolkit.find_correlations(station_id=station_id, var_a=var_a, var_b=var_b, days=days)


@router.get("/ml/clusters")
def get_clusters(db: Session = Depends(get_db_session)):
    features, data_diagnostics = build_station_features(db)
    toolkit = EnvironmentalToolKit(db)
    result = toolkit.clustering_engine.cluster_stations(features)
    return {**result, "data_diagnostics": data_diagnostics}


@router.post("/agent/query", dependencies=[Depends(require_agent_access)])
def ask_jev(request: QueryRequest, db: Session = Depends(get_db_session)):
    """
    Submits an analytical question to Jev.
    Executes tool sequence, enforces non-hallucination, and returns transparent evidence.
    """
    agent = JevAgent(db)
    return agent.process_query(request.query)


@router.get("/scheduler/status")
def get_scheduler_status(db: Session = Depends(get_db_session)):
    """Per-worker leases, last runs and in-process state for observability."""
    return build_scheduler_status(db)


@router.get("/health/live")
def liveness_check():
    """Process liveness: no dependency is touched, so k8s restarts only on a dead API."""
    return {"status": "alive", "platform": "DeepClimate"}


@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db_session)):
    """Readiness: the API can serve only when the database answers a query."""
    checked_at = datetime.datetime.utcnow().isoformat()
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "platform": "DeepClimate",
                "checked_at": checked_at,
                "database": f"unavailable: {type(exc).__name__}",
            },
        )
    freshness = FreshnessMonitor(db).get_valley_freshness_report("PM25")
    return {
        "status": "ready",
        "platform": "DeepClimate",
        "checked_at": checked_at,
        "database": "ok",
        "stations_online": freshness["stations_online"],
    }


@router.get("/health")
def health_check(db: Session = Depends(get_db_session)):
    repo = EnvironmentalRepository(db)
    st_count = len(repo.get_stations(active_only=True))
    freshness = FreshnessMonitor(db).get_valley_freshness_report("PM25")
    total_pm25_stations = freshness["total_stations"]
    online_pm25_stations = freshness["stations_online"]
    freshness_status = (
        "unavailable" if online_pm25_stations == 0
        else "healthy" if total_pm25_stations > 0 and online_pm25_stations == total_pm25_stations
        else "degraded"
    )
    coverage_pct = round(100 * online_pm25_stations / total_pm25_stations, 1) if total_pm25_stations else 0.0

    return {
        "status": freshness_status,
        "api_status": "healthy",
        "platform": "DeepClimate",
        "active_stations": st_count,
        "data_freshness": {
            "status": freshness_status,
            "variable_id": "PM25",
            "total_stations": total_pm25_stations,
            "stations_online": online_pm25_stations,
            "stations_offline": freshness["stations_offline"],
            "coverage_pct": coverage_pct,
            "status_distribution": freshness["status_distribution"],
            "average_lag_seconds": freshness["average_lag_seconds"]
        }
    }
