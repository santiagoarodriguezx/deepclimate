"""Horizon-specific Ridge forecasts with recursive walk-forward evaluation."""

import datetime
import hashlib
import json
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error


FEATURES = [
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "lag_1",
    "lag_2",
    "lag_24",
    "rolling_mean_6",
]
MIN_TRAINING_HOURS = 336
VALIDATION_FOLDS = 3
MAX_HORIZON_HOURS = 72
MODEL_PIPELINE_VERSION = "2.0.0"


def _latest_contiguous_hourly_series(time_series: list[dict[str, Any]]) -> tuple[pd.DataFrame, int]:
    df = pd.DataFrame(time_series)
    if df.empty or not {"timestamp", "value"}.issubset(df.columns):
        return pd.DataFrame(columns=["timestamp", "value"]), 0

    timestamps = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    values = pd.to_numeric(df["value"], errors="coerce")
    invalid_timestamp_count = int(timestamps.isna().sum())
    df = pd.DataFrame({"timestamp": timestamps, "value": values})
    df = df.dropna(subset=["timestamp", "value"])
    df = df[np.isfinite(df["value"])].drop_duplicates("timestamp").sort_values("timestamp").reset_index(drop=True)
    if df.empty:
        return df, invalid_timestamp_count

    gap_starts = df["timestamp"].diff().ne(pd.Timedelta(hours=1))
    latest_run_start = gap_starts.iloc[::-1].idxmax()
    return df.loc[latest_run_start:].reset_index(drop=True), invalid_timestamp_count


def _fingerprint_frame(df: pd.DataFrame) -> str | None:
    if df.empty:
        return None
    rows = [
        (timestamp.isoformat(), float(value))
        for timestamp, value in zip(df["timestamp"], df["value"], strict=True)
    ]
    payload = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def series_fingerprint(time_series: list[dict[str, Any]]) -> str | None:
    """Stable digest of the latest finite continuous hourly run used by training."""
    frame, _invalid_timestamp_count = _latest_contiguous_hourly_series(time_series)
    return _fingerprint_frame(frame)


def _feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    # SIATA timestamps are stored in UTC. Colombia uses UTC-5 year-round, so
    # derive daily/weekly cycles in local time without introducing a dependency.
    local_time = df["timestamp"] - pd.Timedelta(hours=5)
    frame = pd.DataFrame(index=df.index)
    hour_angle = 2 * np.pi * local_time.dt.hour / 24
    weekday_angle = 2 * np.pi * local_time.dt.dayofweek / 7
    frame["hour_sin"] = np.sin(hour_angle)
    frame["hour_cos"] = np.cos(hour_angle)
    frame["weekday_sin"] = np.sin(weekday_angle)
    frame["weekday_cos"] = np.cos(weekday_angle)
    frame["lag_1"] = df["value"].shift(1)
    frame["lag_2"] = df["value"].shift(2)
    frame["lag_24"] = df["value"].shift(24)
    frame["rolling_mean_6"] = df["value"].shift(1).rolling(6).mean()
    return frame


def _diagnostic_base(
    time_series: list[dict[str, Any]],
    df: pd.DataFrame,
    invalid_timestamp_count: int,
    horizon_hours: int,
    required_observations: int,
) -> dict[str, Any]:
    timestamps = pd.to_datetime(
        [row.get("timestamp") for row in time_series], errors="coerce", utc=True,
    ) if time_series else pd.Series(dtype="datetime64[ns, UTC]")
    valid = timestamps.dropna()
    return {
        "horizon_hours": horizon_hours,
        "available_observations": len(df),
        "required_observations": required_observations,
        "temporal_coverage_hours": len(df),
        "observed_time_span_hours": int((valid.max() - valid.min()).total_seconds() // 3600) + 1 if len(valid) else 0,
        "last_valid_observation": df["timestamp"].iloc[-1].isoformat() if not df.empty else None,
        "invalid_timestamp_count": invalid_timestamp_count,
        "missing_variables": [],
        "next_evaluation": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).isoformat(),
    }


def _recursive_forecast(
    history: list[float],
    last_time: pd.Timestamp,
    coefficients: np.ndarray,
    intercept: float,
    horizon_hours: int,
) -> list[float]:
    predictions: list[float] = []
    for lead in range(1, horizon_hours + 1):
        timestamp = last_time + pd.Timedelta(hours=lead)
        local_time = timestamp - pd.Timedelta(hours=5)
        hour_angle = 2 * np.pi * local_time.hour / 24
        weekday_angle = 2 * np.pi * local_time.dayofweek / 7
        features = np.asarray([[
            np.sin(hour_angle),
            np.cos(hour_angle),
            np.sin(weekday_angle),
            np.cos(weekday_angle),
            history[-1],
            history[-2],
            history[-24],
            float(np.mean(history[-6:])),
        ]], dtype=float)
        prediction = max(0.0, float(np.dot(features[0], coefficients) + intercept))
        predictions.append(prediction)
        history.append(prediction)
    return predictions


class EnvironmentalForecaster:
    def diagnose_training(self, time_series: list[dict[str, Any]], horizon_hours: int) -> dict[str, Any]:
        """Report data eligibility without fitting or promoting a model."""
        if horizon_hours < 1 or horizon_hours > MAX_HORIZON_HOURS:
            return {
                "status": "evaluation_failed",
                "horizon_hours": horizon_hours,
                "reason": f"El horizonte debe estar entre 1 y {MAX_HORIZON_HOURS} horas.",
            }
        df, invalid_timestamp_count = _latest_contiguous_hourly_series(time_series)
        required_observations = MIN_TRAINING_HOURS + VALIDATION_FOLDS * horizon_hours
        diagnostics = _diagnostic_base(
            time_series, df, invalid_timestamp_count, horizon_hours, required_observations,
        )
        if df.empty and invalid_timestamp_count:
            return {
                **diagnostics,
                "status": "invalid_observation_timestamps",
                "reason": "No hay timestamps válidos para construir la serie horaria.",
            }
        if len(df) < MIN_TRAINING_HOURS:
            return {
                **diagnostics,
                "status": "insufficient_data",
                "reason": f"Hay {len(df)} horas consecutivas; se requieren {MIN_TRAINING_HOURS} antes de evaluar el horizonte.",
            }
        if len(df) < required_observations:
            return {
                **diagnostics,
                "status": "insufficient_temporal_coverage",
                "reason": f"El horizonte de {horizon_hours} h requiere {required_observations} horas consecutivas para tres ventanas de validación.",
            }
        return {
            **diagnostics,
            "status": "training_pending",
            "reason": "La cobertura satisface el mínimo; falta ejecutar validación walk-forward y comparar baselines.",
        }

    def train(self, time_series: list[dict[str, Any]], horizon_hours: int = 24) -> dict[str, Any]:
        if horizon_hours < 1 or horizon_hours > MAX_HORIZON_HOURS:
            return {
                "status": "evaluation_failed",
                "reason": f"El horizonte debe estar entre 1 y {MAX_HORIZON_HOURS} horas.",
                "horizon_hours": horizon_hours,
            }

        df, invalid_timestamp_count = _latest_contiguous_hourly_series(time_series)
        required_observations = MIN_TRAINING_HOURS + VALIDATION_FOLDS * horizon_hours
        diagnostics = _diagnostic_base(
            time_series, df, invalid_timestamp_count, horizon_hours, required_observations,
        )
        if df.empty and invalid_timestamp_count:
            return {
                **diagnostics,
                "status": "invalid_observation_timestamps",
                "reason": "No hay timestamps válidos para construir la serie horaria.",
            }
        if len(df) < required_observations:
            status = "insufficient_temporal_coverage" if len(df) >= MIN_TRAINING_HOURS else "insufficient_data"
            return {
                **diagnostics,
                "status": status,
                "reason": (
                    f"El horizonte de {horizon_hours} h requiere al menos {required_observations} "
                    f"horas consecutivas: {MIN_TRAINING_HOURS} para ajuste y "
                    f"{VALIDATION_FOLDS} ventanas de validación de {horizon_hours} h."
                ),
            }

        features = _feature_frame(df)
        clean = features.join(df[["timestamp", "value"]]).dropna().reset_index(drop=True)
        # Position in the continuous raw series for each feature/target row.
        clean["raw_position"] = np.arange(len(clean)) + 24
        validation_start = len(df) - VALIDATION_FOLDS * horizon_hours
        fold_predictions: list[float] = []
        fold_actual: list[float] = []
        persistence_predictions: list[float] = []
        seasonal_predictions: list[float] = []
        fold_sizes: list[int] = []

        for fold in range(VALIDATION_FOLDS):
            origin = validation_start + fold * horizon_hours
            end = origin + horizon_hours
            train_rows = clean[clean["raw_position"] < origin]
            if len(train_rows) < MIN_TRAINING_HOURS - 24:
                return {
                    **diagnostics,
                    "status": "insufficient_temporal_coverage",
                    "reason": "Una ventana de validación no conserva el mínimo de horas para ajustar el modelo.",
                    "folds_completed": fold,
                }

            model = Ridge(alpha=1.0).fit(
                train_rows[FEATURES].to_numpy(dtype=float),
                train_rows["value"].to_numpy(dtype=float),
            )
            history = df["value"].iloc[:origin].astype(float).tolist()
            predictions = _recursive_forecast(
                history, df["timestamp"].iloc[origin - 1], model.coef_, float(model.intercept_), horizon_hours,
            )
            actual = df["value"].iloc[origin:end].astype(float).tolist()
            if len(actual) != horizon_hours:
                return {
                    **diagnostics,
                    "status": "evaluation_failed",
                    "reason": "La ventana temporal de validación no está completa.",
                    "folds_completed": fold,
                }

            seasonal_history = df["value"].iloc[:origin].astype(float).tolist()
            seasonal = []
            for _lead in range(horizon_hours):
                seasonal_value = seasonal_history[-24]
                seasonal.append(seasonal_value)
                seasonal_history.append(seasonal_value)

            fold_predictions.extend(predictions)
            fold_actual.extend(actual)
            persistence_predictions.extend([history[-1]] * horizon_hours)
            seasonal_predictions.extend(seasonal)
            fold_sizes.append(len(actual))

        actual_values = np.asarray(fold_actual, dtype=float)
        prediction_values = np.asarray(fold_predictions, dtype=float)
        persistence_values = np.asarray(persistence_predictions, dtype=float)
        seasonal_values = np.asarray(seasonal_predictions, dtype=float)
        mae = float(mean_absolute_error(actual_values, prediction_values))
        persistence_mae = float(mean_absolute_error(actual_values, persistence_values))
        seasonal_mae = float(mean_absolute_error(actual_values, seasonal_values))
        trained_at = datetime.datetime.now(datetime.timezone.utc)

        full_model = Ridge(alpha=1.0).fit(
            clean[FEATURES].to_numpy(dtype=float),
            clean["value"].to_numpy(dtype=float),
        )
        return {
            **diagnostics,
            "status": "trained",
            "model": "ridge_autoregressive_hourly_v2",
            "trained_at": trained_at.isoformat(),
            "training_points": len(clean),
            "validation_points": len(actual_values),
            "validation_folds": VALIDATION_FOLDS,
            "validation_method": "three non-overlapping recursive walk-forward windows",
            "train_start": df["timestamp"].iloc[0].isoformat(),
            "train_end": df["timestamp"].iloc[-1].isoformat(),
            "validation_start": df["timestamp"].iloc[validation_start].isoformat(),
            "validation_end": df["timestamp"].iloc[-1].isoformat(),
            "metrics": {
                "horizon_hours": horizon_hours,
                "mae": round(mae, 4),
                "rmse": round(float(np.sqrt(mean_squared_error(actual_values, prediction_values))), 4),
                "bias": round(float(np.mean(prediction_values - actual_values)), 4),
                "persistence_mae": round(persistence_mae, 4),
                "seasonal_naive_mae": round(seasonal_mae, 4),
                "baseline_mae": round(max(persistence_mae, seasonal_mae), 4),
                "improvement_over_worst_baseline_pct": round(
                    (max(persistence_mae, seasonal_mae) - mae) / max(persistence_mae, seasonal_mae) * 100, 2,
                ) if max(persistence_mae, seasonal_mae) else None,
                "fold_validation_points": fold_sizes,
            },
            "artifact": {
                "model_version": MODEL_PIPELINE_VERSION,
                "training_data_fingerprint": _fingerprint_frame(df),
                "horizon_hours": horizon_hours,
                "features": FEATURES,
                "coefficients": full_model.coef_.tolist(),
                "intercept": float(full_model.intercept_),
                "training_window_hours": len(df),
                "validation_method": "three non-overlapping recursive walk-forward windows",
                "uncertainty": "unavailable: no calibrated prediction interval",
            },
        }

    def forecast(
        self,
        time_series: list[dict[str, Any]],
        artifact: dict[str, Any],
        horizon_hours: int = 24,
    ) -> dict[str, Any]:
        if horizon_hours < 1 or horizon_hours > MAX_HORIZON_HOURS:
            return {"status": "evaluation_failed", "reason": "Horizonte fuera del rango permitido.", "forecast": []}
        if artifact.get("horizon_hours") != horizon_hours:
            return {
                "status": "horizon_not_validated",
                "reason": "El modelo registrado no fue evaluado para este horizonte exacto.",
                "forecast": [],
                "horizon_hours": horizon_hours,
            }

        df, invalid_timestamp_count = _latest_contiguous_hourly_series(time_series)
        if len(df) < 24:
            return {
                "status": "insufficient_temporal_coverage",
                "reason": f"Se requieren 24 horas consecutivas recientes; hay {len(df)}.",
                "forecast": [],
                "invalid_timestamp_count": invalid_timestamp_count,
            }

        history = df["value"].astype(float).tolist()
        point_predictions = _recursive_forecast(
            history,
            df["timestamp"].iloc[-1],
            np.asarray(artifact["coefficients"], dtype=float),
            float(artifact["intercept"]),
            horizon_hours,
        )
        last_time = df["timestamp"].iloc[-1]
        forecasts = [
            {
                "timestamp": (last_time + pd.Timedelta(hours=lead)).isoformat(),
                "prediction": round(value, 2),
            }
            for lead, value in enumerate(point_predictions, start=1)
        ]
        return {
            "status": "available",
            "forecast": forecasts,
            "horizon_hours": horizon_hours,
            "uncertainty_status": "unavailable",
            "experimental": horizon_hours >= 48,
        }
