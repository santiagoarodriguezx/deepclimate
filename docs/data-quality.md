# Data quality and provenance

## Provenance flow

```mermaid
flowchart LR
  RAW[Provider payload / file] --> ADAPTER[Parse and normalize]
  ADAPTER --> VALIDATE[Validate value, unit, station, and time]
  VALIDATE -->|accepted| RECORD[Observation or RegionalDatum]
  VALIDATE -->|invalid or unverified| REJECT[Reject, classify, or retain as non-current]
  RECORD --> SOURCE[Source id and run metadata]
  RECORD --> API[API contract]
  SOURCE --> API
```

Every observation is a station point with canonical variable, value, unit, `observed_at`, quality status/code, source, and ingestion time. Regional records preserve provider, valid time, issue/fetch times, returned coordinates, units, spatial/temporal resolution, and record type. Historical raw archives are retained under the ignored local data directory with hashes and parser/checkpoint metadata.

## Quality behavior

The monitoring layer treats `unvalidated_unit`, `retrieval_timestamp`, `extreme_value`, `doubtful`, and `unvalidated` as invalid for current summaries and temporal analysis. Feeds carrying capture time instead of a measurement time are not relabeled as current observations. Rows with missing quality status are also excluded from queries that explicitly filter invalid statuses because SQL `NULL` is not a positive validation signal.

SIATA local wall-clock timestamps are converted to naive UTC at ingestion. Epoch and provider timestamps are normalized to UTC. The database uses naive UTC timestamps for compatibility with the current schema; API serialization returns ISO timestamps. Dashboard formatting converts times for the user without changing the stored instant.

Quality is specific to the product:

- Air-quality features and models use valid PM2.5 station observations.
- The rainfall event detector accepts only the validated one-hour SIATA feed/unit contract. A retrieval-time snapshot cannot trigger an event.
- Regional forecast/analyis data stays labeled as gridded/model data and is never merged into station observations.
- Correlations use exact UTC-hour matches, finite values, and at least ten pairs. The reported p-value is nominal and not adjusted for serial dependence or seasonality.
- Temporal anomalies need sufficient continuous recent history and indicate unusual values, not confirmed sensor failure.

`quality_status` is not a general probability of correctness. Consumers should read the status, source, timestamp, unit, and measurement type together.
