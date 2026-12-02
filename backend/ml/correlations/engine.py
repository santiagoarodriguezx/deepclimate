"""Descriptive, time-aligned correlations for environmental observations."""

from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr


MIN_ALIGNED_POINTS = 10


def _hourly_series(rows: list[dict[str, Any]], name: str) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    if frame.empty or not {"timestamp", "value"}.issubset(frame.columns):
        return pd.DataFrame(columns=["timestamp", name])

    frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce", utc=True).dt.floor("h")
    frame[name] = pd.to_numeric(frame["value"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", name])
    frame = frame[np.isfinite(frame[name])]
    return frame.groupby("timestamp", as_index=False)[name].mean().sort_values("timestamp")


def _insufficient(
    name_a: str,
    name_b: str,
    *,
    aligned_points: int,
    reason: str,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "variables": [name_a, name_b],
        "status": "insufficient_data",
        "aligned_points": aligned_points,
        "pearson": None,
        "spearman": None,
        "p_value": None,
        "p_value_nominal": None,
        "statistically_significant": None,
        "relationship": reason,
        "lagged_correlations": [],
        "diagnostics": diagnostics or {},
        "causality_disclaimer": "La asociación observada no demuestra causalidad.",
    }


class CorrelationEngine:
    def calculate_correlation(
        self,
        series_a: list[dict[str, Any]],
        series_b: list[dict[str, Any]],
        name_a: str = "Variable A",
        name_b: str = "Variable B",
        max_lags: int = 6,
    ) -> dict[str, Any]:
        """Align finite hourly buckets and calculate descriptive zero/lagged correlations."""
        hourly_a = _hourly_series(series_a, "val_a")
        hourly_b = _hourly_series(series_b, "val_b")
        base_diagnostics = {
            "hourly_points_a": len(hourly_a),
            "hourly_points_b": len(hourly_b),
            "minimum_aligned_points": MIN_ALIGNED_POINTS,
            "max_lag_hours": max(0, min(int(max_lags), 24)),
            "timestamps_normalized_to_utc_hour": True,
        }
        if hourly_a.empty or hourly_b.empty:
            return _insufficient(
                name_a,
                name_b,
                aligned_points=0,
                reason="Una o ambas variables no tienen observaciones horarias válidas.",
                diagnostics=base_diagnostics,
            )

        merged = hourly_a.merge(hourly_b, on="timestamp", how="inner").dropna()
        diagnostics = {
            **base_diagnostics,
            "aligned_coverage_percent": round(100 * len(merged) / max(len(hourly_a), len(hourly_b)), 1),
            "first_aligned_hour": merged["timestamp"].min().isoformat() if not merged.empty else None,
            "last_aligned_hour": merged["timestamp"].max().isoformat() if not merged.empty else None,
        }
        if len(merged) < MIN_ALIGNED_POINTS:
            return _insufficient(
                name_a,
                name_b,
                aligned_points=len(merged),
                reason=f"Solo hay {len(merged)} horas coincidentes; se requieren al menos {MIN_ALIGNED_POINTS}.",
                diagnostics=diagnostics,
            )

        x = merged["val_a"].to_numpy(dtype=float)
        y = merged["val_b"].to_numpy(dtype=float)
        if np.ptp(x) == 0 or np.ptp(y) == 0:
            return _insufficient(
                name_a,
                name_b,
                aligned_points=len(merged),
                reason="Una variable no presenta variación en las horas coincidentes.",
                diagnostics={**diagnostics, "constant_series": True},
            )

        pearson_result = pearsonr(x, y)
        spearman_result = spearmanr(x, y)
        pearson = float(pearson_result.statistic)
        spearman = float(spearman_result.statistic)
        nominal_p_value = float(pearson_result.pvalue)

        lagged = []
        for lag in range(1, base_diagnostics["max_lag_hours"] + 1):
            shifted_b = hourly_b.assign(timestamp=hourly_b["timestamp"] - pd.Timedelta(hours=lag))
            lag_merged = hourly_a.merge(shifted_b, on="timestamp", how="inner").dropna()
            lag_x = lag_merged["val_a"].to_numpy(dtype=float)
            lag_y = lag_merged["val_b"].to_numpy(dtype=float)
            if len(lag_merged) < MIN_ALIGNED_POINTS or np.ptp(lag_x) == 0 or np.ptp(lag_y) == 0:
                continue
            lagged.append({
                "lag_hours": lag,
                "aligned_points": len(lag_merged),
                "correlation": round(float(pearsonr(lag_x, lag_y).statistic), 3),
            })

        if abs(pearson) < 0.2:
            relationship = f"La asociación lineal observada entre {name_a} y {name_b} es débil ({pearson:.2f}) en las horas coincidentes."
        elif pearson < 0:
            strength = "fuerte" if pearson < -0.6 else "moderada"
            relationship = f"En esta muestra aparece una asociación inversa {strength} ({pearson:.2f}) entre {name_a} y {name_b}."
        else:
            strength = "fuerte" if pearson > 0.6 else "moderada"
            relationship = f"En esta muestra aparece una asociación positiva {strength} ({pearson:.2f}) entre {name_a} y {name_b}."

        return {
            "variables": [name_a, name_b],
            "status": "available",
            "aligned_points": len(merged),
            "pearson": round(pearson, 3),
            "spearman": round(spearman, 3),
            "p_value": float(f"{nominal_p_value:.2e}"),
            "p_value_nominal": float(f"{nominal_p_value:.2e}"),
            "statistically_significant": None,
            "significance_note": "El valor p es nominal; no corrige autocorrelación, comparaciones múltiples ni estacionalidad y no establece significancia inferencial.",
            "relationship": relationship,
            "lagged_correlations": lagged,
            "diagnostics": diagnostics,
            "causality_disclaimer": "Asociación descriptiva en horas coincidentes; correlación y rezagos no demuestran causalidad ni dirección física.",
        }
