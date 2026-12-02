# Model validation and promotion

## Forecast evaluation

For horizon `H`, the current gate requires 336 continuous hourly observations for training plus three disjoint validation windows of `H` hours each (`336 + 3H` hours in total). The system rejects gaps and invalid timestamps before fitting. Each fold fits on data strictly before its forecast origin and predicts recursively across the whole horizon, so later steps consume prior model predictions rather than actual target values.

The candidate Ridge is compared on the same held-out timestamps with:

1. Persistence: carry the last observed value across the forecast horizon.
2. Seasonal naive: repeat the previous day's hourly pattern recursively.
3. The currently promoted model for the exact station, variable, and horizon, when one exists.

The candidate must beat the worse MAE of persistence and seasonal naive, and improve on the same-horizon champion before promotion. Validation reports MAE, RMSE, bias, fold sizes, and both baseline MAEs. A horizon is attached to the `ModelRun` record and stored by the additive Alembic migration.

The evaluator stores a SHA-256 fingerprint of the finite, latest continuous hourly series and the pipeline version in the decision audit record. If the next scheduled run sees the same fingerprint and version, it reports `skipped_unchanged_data` instead of repeating the fit. A changed observation or pipeline version permits a new evaluation.

```mermaid
flowchart LR
  CANDIDATE[Candidate and horizon H] --> FOLDS[Three non-overlapping recursive folds]
  FOLDS --> METRICS[Aggregate MAE, RMSE, bias]
  METRICS --> BASELINES[Persistence and seasonal-naive MAE]
  BASELINES --> GATE1{Candidate beats both?}
  GATE1 -->|no| REJECT[Record rejection; keep champion]
  GATE1 -->|yes| CHAMPION{Beats exact-horizon champion?}
  CHAMPION -->|no| REJECT
  CHAMPION -->|yes| PROMOTE[Persist artifact, horizon, metrics and decision]
```

## Interpretation boundaries

- Evaluation is chronological, but it is not a claim of future operational accuracy under drift.
- Reported metrics describe the held-out folds for one station and one horizon. They should not be generalized across the network.
- The raw series must be continuous at one-hour resolution; the system does not fill missing targets to force eligibility.
- The 48/72-hour horizons are experimental. There are no calibrated prediction intervals, exceedance probabilities, or validated health thresholds.
- The model is PM2.5-only. There is no locally validated precipitation model or station-level fusion with regional forecast products.

Eligibility diagnostics are available before training at `/api/ml/training-eligibility`; recorded outcomes and promotion decisions are available through `/api/ml/models` and `/api/jev/decisions`.
