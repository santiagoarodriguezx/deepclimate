# Machine learning

The production-facing station model is Ridge autoregression for PM2.5. It is CPU-only and station-specific. The current experiment uses local daily/weekly cyclical features, lag 1/2/24, and a previous-six-hour rolling mean. The training window is at most 60 days of quality-filtered hourly data; the evaluator then selects the latest continuous hourly run.

```mermaid
flowchart TD
  SERIES[Quality-filtered station series] --> CONTIG[Keep latest continuous hourly run]
  CONTIG --> READY{336 h train + 3 × horizon?}
  READY -->|no| DIAG[Return explicit eligibility reason]
  READY -->|yes| FEATURES[Build cyclical and lag features]
  FEATURES --> WALK[Three recursive walk-forward folds]
  WALK --> COMPARE[Compare candidate with persistence and seasonal naive]
  COMPARE --> CHAMPION[Compare with same-horizon champion]
  CHAMPION -->|passes| REGISTER[Persist artifact and promotion decision]
  CHAMPION -->|fails| KEEP[Keep previous champion; record outcome]
```

Each configured horizon (24, 48, 72 hours) is trained and stored separately. A 72-hour model is never sliced to stand in for a validated 24-hour model. 48- and 72-hour results remain experimental. The inference API returns point forecasts only: no prediction intervals are emitted because there is no calibrated uncertainty method.

The scheduled evaluator fingerprints the latest continuous hourly dataset and pipeline version. When both are unchanged from the last evaluation decision, it skips refitting; a new data fingerprint or pipeline version is required before another candidate fit. This avoids repeating identical work while preserving six-hour screening for arriving data.

The separate short-term nowcast is a recent trend extrapolation for the available station history. Its quality score is a heuristic, not a probability; its lower/upper interval is unavailable. It is shown separately from the validated-horizon registry.

## Eligibility and access

`GET /api/ml/training-eligibility` accepts `station_id`, `variable_id`, and `horizon_hours`; it is read-only and never trains. `GET /api/ml/models` accepts an optional horizon filter. `GET /api/ml/forecasts` serves the latest stored station/horizon outcomes. The model center presents coverage status and experimental labels.

The local database can legitimately contain no eligible model if it lacks long, continuous series. The user interface reports that state instead of lowering data requirements or generating a synthetic forecast. Rainfall modeling and local downscaling are not available because there is no adequate paired local dataset and validated protocol.
