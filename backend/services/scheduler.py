"""Small DB-backed periodic scheduler for the single-service SQLite deployment.

Execution checkpoints live in source_runs; job_leases prevent duplicate runs
when more than one API process is accidentally started against the same DB.
Unsuccessful jobs retry with bounded exponential backoff and never block peers.
"""

import asyncio
import dataclasses
import datetime
import logging
import os
import random
import threading
import uuid
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError

from backend.database.connection import get_db
from backend.database.lease_fencing import reset_current_job_lease, set_current_job_lease
from backend.database.models import JobLease, SourceRun

logger = logging.getLogger(__name__)
PROCESS_OWNER = uuid.uuid4().hex


@dataclasses.dataclass
class WorkerState:
    """In-process observability for one scheduled connector.

    The database remains the source of truth for cross-process leases and run
    history; this state only tells the API what *this* process is doing right
    now (sleeping, running, lease-blocked, failed) without extra queries.
    """

    source_id: str
    interval_seconds: int
    status: str = "starting"
    runs: int = 0
    failures: int = 0
    last_started_at: datetime.datetime | None = None
    last_finished_at: datetime.datetime | None = None
    last_status: str | None = None
    last_error: str | None = None
    next_due_at: datetime.datetime | None = None

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "interval_seconds": self.interval_seconds,
            "process_owner": PROCESS_OWNER,
            "status": self.status,
            "runs": self.runs,
            "failures": self.failures,
            "last_started_at": self.last_started_at.isoformat() if self.last_started_at else None,
            "last_finished_at": self.last_finished_at.isoformat() if self.last_finished_at else None,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "next_due_at": self.next_due_at.isoformat() if self.next_due_at else None,
        }


_WORKERS: dict[str, WorkerState] = {}
_WORKERS_LOCK = threading.Lock()


def get_worker_statuses() -> list[dict]:
    """Snapshot of the workers hosted by this process (empty when standalone)."""
    with _WORKERS_LOCK:
        return [state.to_dict() for state in _WORKERS.values()]


def _seconds_until_due(source_id: str, interval_seconds: int) -> float:
    now = datetime.datetime.utcnow()
    with get_db() as db:
        recent = db.query(SourceRun.finished_at, SourceRun.status).filter(
            SourceRun.source_id == source_id,
        ).order_by(
            SourceRun.finished_at.desc(), SourceRun.id.desc(),
        ).limit(10).all()
    if not recent or recent[0].finished_at is None:
        return 0
    last_finished_at, last_status = recent[0]
    if last_status in {"failed", "partial"}:
        failure_streak = 0
        for run in recent:
            if run.status not in {"failed", "partial"}:
                break
            failure_streak += 1
        base_wait = min(3600, 60 * (2 ** min(max(0, failure_streak - 1), 6)))
        # Spread retries across processes so a provider outage does not cause
        # every DeepClimate deployment to reconnect at the same instant.
        wait = min(3600, base_wait * random.uniform(0.8, 1.2))
    else:
        wait = interval_seconds
    elapsed = max(0.0, (now - last_finished_at).total_seconds())
    return max(0.0, wait - elapsed)


def _claim_lease(job_id: str, owner_id: str, lease_seconds: int) -> bool:
    now = datetime.datetime.utcnow()
    deadline = now + datetime.timedelta(seconds=lease_seconds)
    try:
        with get_db() as db:
            updated = db.query(JobLease).filter(
                JobLease.job_id == job_id,
                JobLease.locked_until <= now,
            ).update({"owner_id": owner_id, "locked_until": deadline, "updated_at": now})
            if updated:
                return True
            db.add(JobLease(job_id=job_id, owner_id=owner_id, locked_until=deadline, updated_at=now))
            db.flush()
            return True
    except IntegrityError:
        # An active lease already exists, or another owner inserted it first.
        return False


def _release_lease(job_id: str, owner_id: str) -> None:
    now = datetime.datetime.utcnow()
    with get_db() as db:
        db.query(JobLease).filter(
            JobLease.job_id == job_id,
            JobLease.owner_id == owner_id,
        ).update({"locked_until": now, "updated_at": now})


def _renew_lease(job_id: str, owner_id: str, lease_seconds: int) -> bool:
    """Extend the lease only while this owner still holds it.

    A long-running connector (historical backfill, large archive) must not lose
    its lease halfway through, otherwise another process could start the same
    job. Returns False when ownership was lost, so the worker can stop.
    """
    now = datetime.datetime.utcnow()
    deadline = now + datetime.timedelta(seconds=lease_seconds)
    with get_db() as db:
        updated = db.query(JobLease).filter(
            JobLease.job_id == job_id,
            JobLease.owner_id == owner_id,
            JobLease.locked_until > now,
        ).update({"locked_until": deadline, "updated_at": now})
        return updated == 1


async def _lease_heartbeat(source_id: str, owner: str, lease_seconds: int, renew_seconds: int, lost: asyncio.Event) -> None:
    while True:
        await asyncio.sleep(renew_seconds)
        try:
            renewed = await asyncio.to_thread(_renew_lease, source_id, owner, lease_seconds)
        except Exception:
            logger.exception("Lease renewal failed source=%s", source_id)
            lost.set()
            return
        if not renewed:
            logger.warning("Lease lost while running source=%s", source_id)
            lost.set()
            return


def _run_under_lease(job: Callable[[], dict], source_id: str, owner: str, lease_seconds: int) -> dict:
    token = set_current_job_lease(source_id, owner, lease_seconds)
    try:
        return job()
    finally:
        reset_current_job_lease(token)


async def periodic_worker(
    source_id: str,
    interval_seconds: int,
    job: Callable[[], dict],
) -> None:
    interval_seconds = max(60, interval_seconds)
    owner = f"{PROCESS_OWNER}:{source_id}"
    state = WorkerState(source_id=source_id, interval_seconds=interval_seconds)
    with _WORKERS_LOCK:
        _WORKERS[source_id] = state
    # Keep the recovery window short after an unclean process exit while
    # allowing a normal source request enough time to finish.
    lease_seconds = max(300, min(interval_seconds, 600))
    renew_seconds = max(30, lease_seconds // 3)
    while True:
        try:
            delay = await asyncio.to_thread(_seconds_until_due, source_id, interval_seconds)
        except Exception as exc:
            state.status = "failed"
            state.failures += 1
            state.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
            logger.exception("Failed to calculate next run source=%s", source_id)
            await asyncio.sleep(60)
            continue
        state.next_due_at = datetime.datetime.utcnow() + datetime.timedelta(seconds=delay)
        if delay > 0:
            state.status = "scheduled"
            await asyncio.sleep(delay)
        state.next_due_at = None
        claimed = await asyncio.to_thread(_claim_lease, source_id, owner, lease_seconds)
        if not claimed:
            state.status = "lease_held"
            await asyncio.sleep(30)
            continue
        state.status = "running"
        state.last_started_at = datetime.datetime.utcnow()
        state.runs += 1
        lost = asyncio.Event()

        task = asyncio.create_task(asyncio.to_thread(_run_under_lease, job, source_id, owner, lease_seconds))
        beat = asyncio.create_task(_lease_heartbeat(source_id, owner, lease_seconds, renew_seconds, lost))
        lost_wait = asyncio.create_task(lost.wait())
        try:
            done, _pending = await asyncio.wait({task, lost_wait}, return_when=asyncio.FIRST_COMPLETED)
            if lost_wait in done and not task.done():
                state.status = "lease_lost"
                state.last_error = "lease ownership lost while the job was running"
                logger.warning("Waiting for fenced job to finish after lease loss source=%s", source_id)
                try:
                    await asyncio.shield(task)
                except Exception:
                    logger.exception("Job failed after lease loss source=%s", source_id)
                continue
            result = await task
            state.last_status = str(result.get("status")) if result else None
            unsuccessful = state.last_status in {"failed", "partial"}
            if unsuccessful:
                state.failures += 1
            state.status = "degraded" if state.last_status == "partial" else "failed" if state.last_status == "failed" else "idle"
            error_detail = result.get("error_message") or result.get("reason")
            if not error_detail and unsuccessful and result.get("errors"):
                error_detail = str(result["errors"])[:300]
            state.last_error = str(error_detail)[:300] if error_detail else None
            logger.info(
                "Scheduled pipeline job finished source=%s status=%s records=%s",
                source_id, result.get("status"), result.get("records_count", result.get("records", 0)),
            )
        except asyncio.CancelledError:
            try:
                await asyncio.shield(task)
            except Exception:
                logger.exception("Scheduled job failed while application was shutting down source=%s", source_id)
            state.status = "stopped"
            raise
        except Exception as exc:
            state.status = "failed"
            state.failures += 1
            state.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
            logger.exception("Scheduled pipeline job failed source=%s", source_id)
            # A failed run might not have reached the source-run log.
            await asyncio.sleep(60)
        finally:
            state.last_finished_at = datetime.datetime.utcnow()
            beat.cancel()
            lost_wait.cancel()
            await asyncio.gather(beat, lost_wait, return_exceptions=True)
            await asyncio.to_thread(_release_lease, source_id, owner)


async def run_once_with_lease(source_id: str, job: Callable[[], dict]) -> dict:
    """Run one operator-triggered job under the same renewable lease as its worker."""
    owner = f"{PROCESS_OWNER}:manual:{uuid.uuid4().hex}"
    lease_seconds = 300
    renew_seconds = 60
    claimed = await asyncio.to_thread(_claim_lease, source_id, owner, lease_seconds)
    if not claimed:
        return {"source_id": source_id, "status": "lease_held"}

    task = asyncio.create_task(
        asyncio.to_thread(_run_under_lease, job, source_id, owner, lease_seconds),
        name=f"manual:{source_id}",
    )
    lost = asyncio.Event()
    beat = asyncio.create_task(
        _lease_heartbeat(source_id, owner, lease_seconds, renew_seconds, lost),
        name=f"manual-heartbeat:{source_id}",
    )
    lost_wait = asyncio.create_task(lost.wait())
    try:
        done, _pending = await asyncio.wait({task, lost_wait}, return_when=asyncio.FIRST_COMPLETED)
        if lost_wait in done and not task.done():
            logger.warning("Manual job lease lost; draining connector before return source=%s", source_id)
            await asyncio.shield(task)
        return await task
    except asyncio.CancelledError:
        try:
            await asyncio.shield(task)
        except Exception:
            logger.exception("Manual job failed during shutdown source=%s", source_id)
        raise
    finally:
        beat.cancel()
        lost_wait.cancel()
        await asyncio.gather(beat, lost_wait, return_exceptions=True)
        await asyncio.to_thread(_release_lease, source_id, owner)


def build_scheduler_status(db) -> dict:
    """Combine DB leases and run history with this process's worker state."""
    from sqlalchemy import desc

    now = datetime.datetime.utcnow()
    leases = {lease.job_id: lease for lease in db.query(JobLease).all()}
    recent_runs = db.query(SourceRun).order_by(desc(SourceRun.id)).limit(300).all()
    latest_by_source: dict[str, SourceRun] = {}
    latest_success_by_source: dict[str, SourceRun] = {}
    for run in recent_runs:
        latest_by_source.setdefault(run.source_id, run)
        if run.status in {"success", "empty"}:
            latest_success_by_source.setdefault(run.source_id, run)
    process_state = {item["source_id"]: item for item in get_worker_statuses()}
    workers = []
    for source_id, interval_seconds, _job in pipeline_jobs():
        lease = leases.get(source_id)
        run = latest_by_source.get(source_id)
        active_lease = bool(lease and lease.locked_until and lease.locked_until > now)
        workers.append({
            "source_id": source_id,
            "interval_seconds": interval_seconds,
            "active_lease": active_lease,
            "lease": {
                "owner_id": lease.owner_id,
                "locked_until": lease.locked_until.isoformat() if lease.locked_until else None,
                "updated_at": lease.updated_at.isoformat() if lease.updated_at else None,
            } if lease else None,
            "last_run": run.to_dict() if run else None,
            "last_successful_run": (
                latest_success_by_source[source_id].to_dict()
                if source_id in latest_success_by_source else None
            ),
            "process": process_state.get(source_id),
        })
    return {
        "generated_at": now.isoformat(),
        "process_owner": PROCESS_OWNER,
        "embedded_workers": bool(process_state),
        "workers": workers,
    }


def pipeline_jobs() -> list[tuple[str, int, Callable[[], dict]]]:
    """Each connector runs on its own worker and can fail/retry independently."""
    from backend.ingestion.external_sources import (
        run_ideam_radar_job, run_nasa_power_job, run_open_meteo_job,
    )
    from backend.ingestion.siata.historical import run_scheduled_historical_job
    from backend.services.automl import run_auto_ml_job
    from backend.services.forecasting import run_forecast_job
    from backend.services.ingestion import run_scheduled_discovery_job, run_scheduled_siata_job

    def interval(name: str, fallback: int, minimum: int = 60) -> int:
        try:
            return max(minimum, int(os.getenv(name, str(fallback))))
        except ValueError:
            return fallback

    jobs = []
    if os.getenv("SIATA_SYNC_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("siata", interval("SIATA_SYNC_INTERVAL_SECONDS", 300), run_scheduled_siata_job))
    if os.getenv("SIATA_DISCOVERY_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("siata_discovery", interval("SIATA_DISCOVERY_INTERVAL_SECONDS", 86400), run_scheduled_discovery_job))
    if os.getenv("SIATA_HISTORICAL_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("siata_historical", interval("SIATA_HISTORICAL_INTERVAL_SECONDS", 86400), run_scheduled_historical_job))
    if os.getenv("OPEN_METEO_SYNC_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("open_meteo", interval("OPEN_METEO_SYNC_INTERVAL_SECONDS", 10800), run_open_meteo_job))
    if os.getenv("NASA_POWER_SYNC_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("nasa_power", interval("NASA_POWER_SYNC_INTERVAL_SECONDS", 86400), run_nasa_power_job,))
    if os.getenv("IDEAM_RADAR_CATALOG_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("ideam_radar", interval("IDEAM_RADAR_CATALOG_INTERVAL_SECONDS", 21600), run_ideam_radar_job))
    if os.getenv("SIATA_AUTO_ML_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("automl", interval("SIATA_AUTO_ML_INTERVAL_SECONDS", 21600), run_auto_ml_job))
    if os.getenv("SIATA_FORECASTS_ENABLED", "true").lower() not in {"0", "false", "no"}:
        jobs.append(("model_forecasts", interval("SIATA_FORECAST_INTERVAL_SECONDS", 300), run_forecast_job))
    return jobs
