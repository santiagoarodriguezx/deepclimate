# Scheduler

`python -m backend.scheduler_main` starts the standalone scheduler. In Docker Compose, the API sets `DEEPCLIMATE_EMBEDDED_WORKERS=false` and the scheduler runs separately against the same persistent database. For local development, the API lifespan can host embedded workers. Do not intentionally run both sets without understanding that they share the same lease table.

```mermaid
sequenceDiagram
  participant W as Worker
  participant DB as Database
  participant S as Source job
  W->>DB: Read latest run / calculate due time
  W->>DB: Claim lease conditionally
  alt lease unavailable
    W-->>W: Wait and retry
  else lease acquired
    W->>S: Run connector in worker thread
    loop while job runs
      W->>DB: Renew lease heartbeat
    end
    S-->>W: Result or error
    W->>DB: Store run and release owned lease
  end
```

The persistent lease is claimed with a conditional update/insert and renewed only while the owner has a live lease. Due-time calculation reads scalar run fields before closing its session; if that read fails, the worker logs the error and retries after one minute instead of terminating. The API status route reports configured workers, due interval, active lease owner/deadline, latest source run, and process-local worker state. Failed and partial runs use bounded exponential retry delay, capped at one hour with ±20% jitter; peer jobs remain independent. Returned failed/partial results update worker failure count and last error as well as the durable source-run history. `GET /api/scheduler/status` is the operator view.

## Failure and recovery limits

- An expired lease can be claimed by a later process. A failed renewal is treated as lease loss.
- A Python thread running a connector cannot be safely killed by cancelling the awaiting asyncio task. The worker waits for that thread to finish before retrying locally.
- On normal task cancellation, the worker shields and drains the connector task before releasing its lease. A hung connector can therefore delay shutdown; provider timeouts bound HTTP work, but archive parsing has no hard thread-kill mechanism.
- Every scheduler and manual job carries its lease owner into database sessions. Before a transaction commits, a conditional lease-row update must prove that the owner is still active; the update and application data commit atomically. A stale worker therefore cannot commit database results after takeover. This cannot stop an already-running thread or fence external/filesystem side effects, so it is not exactly-once execution.
- A process crash can leave a lease until its short expiry window. Run status is durable in `source_runs`; process-local heartbeat state is not.
- Retry jitter and leases prevent synchronized/redundant runs within this scheduler design, but there is no cross-process provider-wide rate-limit token bucket. Keep one scheduler with SQLite and observe provider limits before increasing concurrency.
- Connectors apply a small in-process minimum spacing per provider host and honor numeric or HTTP-date `Retry-After` headers for transient responses. This pacing is best effort across API/scheduler processes and does not replace a provider-wide quota service.
- Inspect source errors and last success before manually replaying an ingestion job. The backfill checkpoints and uniqueness constraint make normal replay resumable/idempotent, but operators should still preserve the database and raw archive.

Intervals and job enable flags are listed in [README configuration](../README.md#configuración). A worker can be disabled with its corresponding `*_ENABLED=false` setting.

An enabled job can be invoked once from an operator shell with `uv run python -m backend.job_runner <job_id>`. The allowlist comes from configured `pipeline_jobs()`; the command claims and renews the same database lease as the periodic worker and exits with a nonzero status when the lease is held or the run fails/partially fails. Historical backfill remains bounded by its configured archive/sheet limits.
