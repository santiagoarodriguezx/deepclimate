# Architecture

DeepClimate is a single-region environmental data application for Medellín and the Aburrá Valley. FastAPI serves the API, Next.js serves the dashboard, and scheduled workers persist provider runs and observations in the configured SQLAlchemy database. SQLite is the supported local and Compose default; this deployment is designed around one database file and a single writer.

```mermaid
flowchart LR
  SIATA[SIATA observations] --> AD[Source adapters]
  OM[Open-Meteo] --> EXT[Regional source adapters]
  NP[NASA POWER] --> EXT
  IDEAM[IDEAM radar catalog] --> EXT
  AD --> Q[Normalize, validate, provenance]
  EXT --> Q
  Q --> DB[(SQLite / SQLAlchemy)]
  DB --> API[FastAPI]
  DB --> ML[Forecasts, anomalies, correlations, clusters]
  ML --> DB
  DB --> WEB[Next.js dashboard]
  API --> JEV[Jev policies and tools]
  JEV -. optional remote explanation .-> LLM[NVIDIA NIM / OpenRouter]
  GIBS[NASA GIBS tiles] -. browser visualization .-> WEB
```

## Boundaries

- `observations` are point measurements from stations. `regional_data` stores gridded forecasts and analyses with provider, valid time, issue/fetch times, and resolution. They are not interchangeable.
- `source_runs` records connector and model activity; `job_leases` coordinates periodic work. Model artifacts are stored separately from measurement rows.
- `/api/dashboard` provides a consolidated read snapshot. The frontend queries specialized routes for station detail, sources, models, and operations.
- The API can host embedded workers for local development. Compose runs a standalone scheduler and disables embedded API workers.
- NASA GIBS is fetched as a visual tile layer in the browser. Tile colors are not sampled into the data store or ML pipeline.

## Runtime limits

Database commits from scheduler and manual jobs are fenced by a conditional lease-owner update in the same transaction as the job data. SQLite and leases still do not turn this setup into a highly available multi-writer service: worker threads cannot be forcibly stopped at arbitrary points, external/filesystem effects are not fenced, and provider rate budgets are process-local. Keep one scheduler with SQLite. See [scheduler](scheduler.md) and [deployment](deployment.md).
