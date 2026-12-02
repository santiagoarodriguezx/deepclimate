# Operations

## Daily status review

1. Check `/api/health/live` for process liveness and `/api/health/ready` for database readiness. `/api/health` reports API availability separately from PM2.5 freshness; its overall status is `degraded` for partial station coverage and `unavailable` when no PM2.5 station is online. The payload includes the fresh-station count, denominator, coverage percentage, and status distribution.
2. Read `/api/scheduler/status` for active leases, last source runs, interval, process-local state and failure details.
3. Read `/api/sources` and `/api/sources/data` for connector state and regional coverage. A credential being present does not imply a successful provider call.
4. Review `/api/events` for active events and the operations page for freshness/anomaly context.
5. Investigate the source-run error and connector logs before replaying a failed source. Avoid running a second scheduler against the SQLite file.

The source catalog selects one latest run per source with a ranked database query; it does not load the full run history into application memory. Scheduler status is a bounded recent-run snapshot plus the persistent lease rows.

## Anomalies and alerts

```mermaid
flowchart TD
  OBS[Recent quality-filtered PM2.5 observations] --> WINDOW[30-day station series]
  WINDOW --> COVERAGE{At least 72 continuous hourly points?}
  COVERAGE -->|no| OMIT[Report insufficient history]
  COVERAGE -->|yes| DETECT[Temporal statistical detector]
  DETECT --> RUN{Unusual point persists in a qualifying run?}
  RUN -->|no| NONE[No event]
  RUN -->|yes| EVENT[Persist temporal_anomaly event]
  EVENT --> REVIEW[Operator reviews station and raw context]
```

The event identifies a statistical departure and is not a verified sensor fault, health warning, or causal diagnosis. Rainfall events use only the validated SIATA one-hour source/unit contract. Do not interpret capture-time snapshots as rainfall accumulation.

## Retention

Retention is preview-first and disabled by default. Set only the desired day limits in `.env.example`-documented variables, review the normal preview output, take and verify a backup, then set `DEEPCLIMATE_RETENTION_ENABLED=true` and deliberately run `uv run python -m backend.database.retention --apply`. No cleanup is scheduled automatically. Ingestion checkpoints, model artifacts, active events and source provenance are not retention targets. Never use retention as a substitute for archival policy.

## Logs and incident notes

Set `DEEPCLIMATE_LOG_FORMAT=json` for one JSON object per line in containers. `DEEPCLIMATE_LOG_LEVEL` controls verbosity. API responses include `X-Request-ID`; application logs include the same request identifier, service name, level, logger and timestamp when the call is in process. Logs include exception classes and stack traces for service diagnosis; protect them like operational records and do not put credentials or request authorization headers in messages. During an incident, preserve the database and raw archive directory before attempting replay or repair.
