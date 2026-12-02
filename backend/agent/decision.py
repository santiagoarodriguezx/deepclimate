"""Typed Jev policy decisions for automated source and ML operations.

The repository has no Typesafe SDK, endpoint contract, or configured provider.
Until those are supplied, Jev uses this deterministic, auditable fallback.
The API boundary is intentionally narrow: it cannot run arbitrary commands.
"""

import datetime
import json
import math
import os
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.database.models import JevDecisionRecord, SourceRun


INGESTION_POLICY_VERSION = "ingestion-policy-v1"
INGESTION_SOURCE_FLAGS = {
    "siata": "SIATA_SYNC_ENABLED",
    "siata_discovery": "SIATA_DISCOVERY_ENABLED",
    "siata_historical": "SIATA_HISTORICAL_ENABLED",
    "open_meteo": "OPEN_METEO_SYNC_ENABLED",
    "nasa_power": "NASA_POWER_SYNC_ENABLED",
    "ideam_radar": "IDEAM_RADAR_CATALOG_ENABLED",
    "model_forecasts": "SIATA_FORECASTS_ENABLED",
}


def ingestion_failure_count(db: Session, source_id: str) -> int:
    """Count the current consecutive failed runs for policy audit and retry classification."""
    recent = db.query(SourceRun.status).filter(
        SourceRun.source_id == source_id,
        SourceRun.finished_at.isnot(None),
    ).order_by(SourceRun.finished_at.desc(), SourceRun.id.desc()).limit(10).all()
    failures = 0
    for (status,) in recent:
        if status not in {"failed", "partial"}:
            break
        failures += 1
    return failures


class TypesafePolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["ingest_source", "train_candidate", "promote_model"]
    subject: str = Field(min_length=1, max_length=128)
    evidence: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class TypesafePolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    reason: str = Field(min_length=1, max_length=500)


class TypesafeDecisionProvider(Protocol):
    """Narrow adapter contract; no guessed HTTP endpoint is called."""

    def decide(self, request: TypesafePolicyRequest) -> TypesafePolicyResponse: ...


class JevDecision(BaseModel):
    action: str
    subject: str
    allowed: bool
    reason: str
    outcome: Literal["allow", "defer", "skip", "retry", "quarantine", "reject"] = "allow"
    policy_version: str = "jev-deterministic-v1"
    engine: str = "jev_deterministic_v1"
    external_provider_status: str = "unavailable"
    evidence: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class JevDecisionEngine:
    """Safety rules that keep data ingestion independent and ML promotion gated."""

    @staticmethod
    def provider_status() -> dict[str, str]:
        return {
            "provider": "Typesafe",
            "status": "unavailable",
            "reason": "No Typesafe SDK, service URL, or request/response contract exists in this project copy.",
            "fallback": "jev_deterministic_v1",
        }

    def decide_ingestion(
        self,
        source_id: str,
        *,
        enabled: bool | None = None,
        due: bool = True,
        failure_count: int = 0,
    ) -> JevDecision:
        known_source = source_id in INGESTION_SOURCE_FLAGS
        setting_name = INGESTION_SOURCE_FLAGS.get(source_id)
        if enabled is None:
            configured = bool(setting_name) and os.getenv(setting_name, "true").strip().lower() not in {
                "0", "false", "no", "off",
            }
        else:
            configured = enabled
        evidence = {
            "configured_enabled": configured,
            "due": due,
            "consecutive_failures": max(0, int(failure_count)),
            "known_source": known_source,
            "configuration_flag": setting_name,
        }
        if not known_source:
            return JevDecision(action="ingest_source", subject=source_id, allowed=False, outcome="quarantine",
                               policy_version=INGESTION_POLICY_VERSION,
                               reason="La fuente no pertenece al catálogo de ingesta habilitado por política.", evidence=evidence)
        if not configured:
            return JevDecision(action="ingest_source", subject=source_id, allowed=False,
                               outcome="skip", policy_version=INGESTION_POLICY_VERSION,
                               reason="La fuente está desactivada por configuración.", evidence=evidence)
        if not due:
            return JevDecision(action="ingest_source", subject=source_id, allowed=False,
                               outcome="defer", policy_version=INGESTION_POLICY_VERSION,
                               reason="La siguiente ejecución aún no está vencida.", evidence=evidence)
        if failure_count > 0:
            return JevDecision(action="ingest_source", subject=source_id, allowed=True, outcome="retry",
                               policy_version=INGESTION_POLICY_VERSION,
                               reason="La fuente está habilitada; se autoriza el reintento por fallo previo.", evidence=evidence)
        return JevDecision(action="ingest_source", subject=source_id, allowed=True,
                           outcome="allow", policy_version=INGESTION_POLICY_VERSION,
                           reason="La fuente está habilitada y su intervalo de actualización venció.", evidence=evidence)

    def decide_model_candidate(
        self,
        subject: str,
        *,
        dataset_ready: bool,
        mae: float | None,
        baseline_mae: float | None,
        champion_mae: float | None = None,
    ) -> JevDecision:
        evidence = {
            "dataset_ready": dataset_ready,
            "mae": mae,
            "baseline_mae": baseline_mae,
            "champion_mae": champion_mae,
        }
        if not dataset_ready:
            return JevDecision(action="promote_model", subject=subject, allowed=False,
                               outcome="reject",
                               reason="La serie no cumple los requisitos de cobertura y continuidad para evaluación temporal.", evidence=evidence)
        if mae is None or baseline_mae is None or not math.isfinite(mae) or not math.isfinite(baseline_mae):
            return JevDecision(action="promote_model", subject=subject, allowed=False,
                               outcome="reject",
                               reason="Faltan métricas temporales finitas para evaluar el candidato.", evidence=evidence)
        if mae < 0 or baseline_mae < 0:
            return JevDecision(action="promote_model", subject=subject, allowed=False,
                               outcome="reject",
                               reason="Las métricas de error deben ser no negativas.", evidence=evidence)
        if mae >= baseline_mae:
            return JevDecision(action="promote_model", subject=subject, allowed=False,
                               outcome="reject",
                               reason="El candidato no supera ambos baselines ingenuos en MAE.", evidence=evidence)
        if champion_mae is not None and (not math.isfinite(champion_mae) or mae >= champion_mae):
            return JevDecision(action="promote_model", subject=subject, allowed=False,
                               outcome="reject",
                               reason="El candidato no mejora estrictamente el MAE del modelo campeón.", evidence=evidence)
        return JevDecision(action="promote_model", subject=subject, allowed=True,
                           reason="El candidato supera persistencia y seasonal naive y mejora al campeón del mismo horizonte, si existe.", evidence=evidence)


def persist_decision(db: Session, decision: JevDecision) -> JevDecisionRecord:
    metadata = {
        "outcome": decision.outcome,
        "policy_version": decision.policy_version,
        "evidence": decision.evidence,
    }
    record = JevDecisionRecord(
        action=decision.action,
        subject=decision.subject,
        allowed=decision.allowed,
        reason=decision.reason,
        engine=decision.engine,
        external_provider_status=decision.external_provider_status,
        created_at=datetime.datetime.utcnow(),
        metadata_json=json.dumps(metadata, ensure_ascii=False, allow_nan=False),
    )
    db.add(record)
    db.flush()
    return record


def decision_run_metadata(decision: JevDecision, record: JevDecisionRecord) -> dict:
    """Link a durable execution result to the policy decision that authorized it."""
    return {
        "decision_id": record.id,
        "outcome": decision.outcome,
        "policy_version": decision.policy_version,
        "allowed": decision.allowed,
        "reason": decision.reason,
        "evidence": decision.evidence,
    }
