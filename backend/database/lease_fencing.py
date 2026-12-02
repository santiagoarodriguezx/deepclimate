"""Fence database commits made by jobs that no longer own their lease."""

import contextvars
import datetime

from sqlalchemy.orm import Session

from backend.database.models import JobLease


class JobLeaseLost(RuntimeError):
    """Raised when a job tries to commit after its lease was lost or expired."""


_current_job_lease: contextvars.ContextVar[tuple[str, str, int] | None] = contextvars.ContextVar(
    "deepclimate_job_lease", default=None,
)


def set_current_job_lease(job_id: str, owner_id: str, lease_seconds: int):
    return _current_job_lease.set((job_id, owner_id, lease_seconds))


def reset_current_job_lease(token) -> None:
    _current_job_lease.reset(token)


def fence_job_commit(session: Session) -> None:
    """Atomically extend a still-owned lease in the transaction being committed.

    Updating the lease row holds its database write lock until the job's data
    commits. If ownership changed or the lease expired, the entire transaction
    is rejected so a stale worker cannot publish results after takeover.
    """
    lease = _current_job_lease.get()
    if lease is None:
        return
    job_id, owner_id, lease_seconds = lease
    now = datetime.datetime.utcnow()
    updated = session.query(JobLease).filter(
        JobLease.job_id == job_id,
        JobLease.owner_id == owner_id,
        JobLease.locked_until > now,
    ).update(
        {
            JobLease.locked_until: now + datetime.timedelta(seconds=lease_seconds),
            JobLease.updated_at: now,
        },
        synchronize_session=False,
    )
    if updated != 1:
        raise JobLeaseLost(f"Job {job_id} no longer owns an active lease.")
