# Ingestion

## Flow

```mermaid
flowchart TD
  DUE[Independent scheduled source job] --> LEASE[Claim source lease]
  LEASE -->|busy| WAIT[Wait for next due time]
  LEASE -->|owned| FETCH[Fetch source with bounded client timeout]
  FETCH --> PARSE[Parse, normalize units and time]
  PARSE --> VALIDATE[Apply source-specific quality contract]
  VALIDATE --> PERSIST[Deduplicate and persist]
  PERSIST --> RUN[Record source run and checkpoint]
  FETCH -->|failure| ERROR[Record bounded failure and retry later]
  PARSE -->|failure| ERROR
```

SIATA live observations, endpoint discovery, historical archives, Open-Meteo, NASA POWER, and the IDEAM metadata catalog run as independent jobs. A source failure does not stop unrelated jobs. Connectors use bounded HTTP clients and record source-run outcomes; normalized observation inserts use the station/variable/time uniqueness key to avoid duplicate rows.

## Historical SIATA archives

`SIATA_HISTORICAL_ENABLED` controls the scheduled backfill. Each invocation selects a bounded number of archives and XLS sheets, verifies the downloaded archive digest, enforces compressed/uncompressed size limits, and normalizes station-local timestamps to UTC. Per-sheet checkpoints record parser version, processed sheet names, counts, pending sheets, and errors. An archive is marked completed only when all sheets were processed. A parse failure remains visible and is not counted as a successful checkpoint. Previously completed archives from older parser versions are eligible for replay and row-level deduplication.

Historical station codes resolve against canonical station IDs and codes. Rows with no unique catalog match are skipped and counted by code in the checkpoint; they do not block the rest of the sheet or archive. The raw archive remains available for replay if authoritative station metadata is added later. Do not create active stations or coordinates from an unmatched historical code alone.

Raw files and the SQLite database live under `data/`, which is ignored by Git. Preserve this directory and take a database backup before schema or retention operations.

## Regional connectors

Open-Meteo forecast vintages and NASA POWER daily analyses are stored as regional records. NASA POWER requests explicitly select `time-standard=UTC`, supported by its [official Daily API](https://power.larc.nasa.gov/docs/services/api/temporal/daily/); each daily valid time represents midnight UTC at the start of that UTC date, and the selected time standard is retained in record and run metadata. The latest provider response does not overwrite the time meaning of older records: valid time and issue/fetch time remain distinct. IDEAM integration stores a delayed archive index only. GIBS is a browser tile service, not an ingestion adapter.

See [data sources](data-sources.md), [quality](data-quality.md), and [scheduler](scheduler.md) for provider limits and operating details.
