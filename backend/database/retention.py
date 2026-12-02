"""Preview-first, explicitly enabled retention for selected operational data."""

import argparse
import datetime
import json
import os
from dataclasses import dataclass

from backend.database.connection import SessionLocal
from backend.database.models import EnvironmentalEvent, JevDecisionRecord, Observation, SourceRun


@dataclass(frozen=True)
class RetentionTarget:
    name: str
    environment_key: str
    model: type
    timestamp_field: str
    inactive_only: bool = False


TARGETS = (
    RetentionTarget("observations", "DEEPCLIMATE_RETENTION_OBSERVATIONS_DAYS", Observation, "observed_at"),
    RetentionTarget("source_runs", "DEEPCLIMATE_RETENTION_SOURCE_RUNS_DAYS", SourceRun, "started_at"),
    RetentionTarget(
        "inactive_events", "DEEPCLIMATE_RETENTION_INACTIVE_EVENTS_DAYS",
        EnvironmentalEvent, "detected_at", inactive_only=True,
    ),
    RetentionTarget("jev_decisions", "DEEPCLIMATE_RETENTION_JEV_DECISIONS_DAYS", JevDecisionRecord, "created_at"),
)


def _configured_days(target: RetentionTarget) -> int | None:
    raw = os.getenv(target.environment_key, "").strip()
    if not raw:
        return None
    try:
        days = int(raw)
    except ValueError as exc:
        raise ValueError(f"{target.environment_key} debe ser un número entero de días.") from exc
    if not 1 <= days <= 36500:
        raise ValueError(f"{target.environment_key} debe estar entre 1 y 36500 días.")
    return days


def _query(db, target: RetentionTarget, cutoff: datetime.datetime):
    model = target.model
    timestamp_column = getattr(model, target.timestamp_field)
    query = db.query(model).filter(timestamp_column < cutoff)
    if target.inactive_only:
        query = query.filter(model.active.is_(False))
    return query


def run_retention(*, apply: bool = False, batch_size: int = 1000) -> dict:
    if batch_size < 1 or batch_size > 10000:
        raise ValueError("batch_size debe estar entre 1 y 10000.")
    enabled = os.getenv("DEEPCLIMATE_RETENTION_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    if apply and not enabled:
        raise RuntimeError("La retención está desactivada; establece DEEPCLIMATE_RETENTION_ENABLED=true para aplicar eliminaciones.")

    now = datetime.datetime.utcnow()
    db = SessionLocal()
    results = []
    try:
        for target in TARGETS:
            days = _configured_days(target)
            if days is None:
                results.append({"target": target.name, "status": "disabled", "deleted": 0})
                continue

            cutoff = now - datetime.timedelta(days=days)
            query = _query(db, target, cutoff)
            eligible = query.count()
            deleted = 0
            if apply:
                timestamp_column = getattr(target.model, target.timestamp_field)
                while True:
                    ids = [row[0] for row in query.order_by(timestamp_column).limit(batch_size).with_entities(target.model.id).all()]
                    if not ids:
                        break
                    deleted += db.query(target.model).filter(target.model.id.in_(ids)).delete(synchronize_session=False)
                    db.commit()

            results.append({
                "target": target.name,
                "status": "applied" if apply else "preview",
                "retention_days": days,
                "cutoff_utc": cutoff.isoformat(),
                "eligible": eligible,
                "deleted": deleted,
                "batch_size": batch_size,
            })
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return {"generated_at_utc": now.isoformat(), "apply_enabled": enabled, "applied": apply, "targets": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Vista previa y ejecución controlada de retención DeepClimate")
    parser.add_argument("--apply", action="store_true", help="Ejecutar eliminaciones; requiere habilitación explícita por entorno")
    parser.add_argument("--batch-size", type=int, default=1000, help="Máximo de filas por transacción (1–10000)")
    args = parser.parse_args()
    try:
        result = run_retention(apply=args.apply, batch_size=args.batch_size)
    except (RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
