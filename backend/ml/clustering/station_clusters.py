"""Exploratory station clustering over scaled temporal and concentration features."""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


FEATURE_CANDIDATES = (
    "mean_pm25",
    "std_pm25",
    "p95_pm25",
    "morning_mean_pm25",
    "evening_mean_pm25",
    "altitude_m",
)


class StationClusterEngine:
    def __init__(self, n_clusters: int = 3):
        self.n_clusters = max(2, n_clusters)

    def cluster_stations(self, station_feature_list: list[dict[str, Any]]) -> dict[str, Any]:
        base = {
            "n_clusters": 0,
            "clusters": [],
            "diagnostics": {
                "candidate_stations": len(station_feature_list),
                "eligible_stations": 0,
                "requested_clusters": self.n_clusters,
                "feature_pipeline": "median imputation, StandardScaler, KMeans",
            },
        }
        if not station_feature_list:
            return {**base, "status": "insufficient_data", "reason": "No hay estaciones con cobertura horaria suficiente."}

        frame = pd.DataFrame(station_feature_list)
        required = {"station_id", "station_name", "current_pm25", *FEATURE_CANDIDATES[:-1]}
        missing_columns = sorted(required - set(frame.columns))
        if missing_columns:
            return {
                **base,
                "status": "insufficient_data",
                "reason": "Faltan features de estación para un agrupamiento multivariable.",
                "diagnostics": {**base["diagnostics"], "missing_columns": missing_columns},
            }

        columns = []
        omitted = []
        for column in FEATURE_CANDIDATES:
            if column not in frame:
                continue
            numeric = pd.to_numeric(frame[column], errors="coerce")
            numeric = numeric.where(np.isfinite(numeric))
            coverage = int(numeric.notna().sum())
            if coverage / len(frame) >= 0.8:
                frame[column] = numeric
                columns.append(column)
            else:
                omitted.append(column)
        if len(columns) < 2:
            return {
                **base,
                "status": "insufficient_data",
                "reason": "Se requieren al menos dos features ambientales con cobertura suficiente.",
                "diagnostics": {**base["diagnostics"], "features_used": columns, "features_omitted": omitted},
            }

        frame["current_pm25"] = pd.to_numeric(frame["current_pm25"], errors="coerce")
        frame = frame[np.isfinite(frame[columns].to_numpy(dtype=float)).any(axis=1)]
        frame = frame.dropna(subset=["station_id", "station_name", "current_pm25"]).reset_index(drop=True)
        if len(frame) < 3:
            return {
                **base,
                "status": "insufficient_data",
                "reason": "Se necesitan al menos tres estaciones elegibles para un agrupamiento exploratorio.",
                "diagnostics": {**base["diagnostics"], "eligible_stations": len(frame), "features_used": columns},
            }

        values = frame[columns].to_numpy(dtype=float)
        imputer = SimpleImputer(strategy="median")
        imputed = imputer.fit_transform(values)
        scaler = StandardScaler()
        scaled = scaler.fit_transform(imputed)
        unique_rows = np.unique(scaled, axis=0).shape[0]
        cluster_count = min(self.n_clusters, len(frame), unique_rows)
        if cluster_count < 2:
            return {
                **base,
                "status": "insufficient_data",
                "reason": "Las estaciones no presentan variación suficiente para formar grupos distintos.",
                "diagnostics": {
                    **base["diagnostics"],
                    "eligible_stations": len(frame),
                    "unique_feature_rows": unique_rows,
                    "features_used": columns,
                    "features_omitted": omitted,
                },
            }

        model = KMeans(n_clusters=cluster_count, random_state=42, n_init=20).fit(scaled)
        labels = model.labels_
        frame["cluster_id"] = labels
        means = frame.groupby("cluster_id")["mean_pm25"].mean().sort_values(ascending=False)
        label_map = {old: new for new, old in enumerate(means.index)}
        frame["cluster_id"] = frame["cluster_id"].map(label_map)
        distinct_labels = int(np.unique(labels).size)

        groups = []
        for cluster_id in sorted(frame["cluster_id"].unique()):
            subset = frame[frame["cluster_id"] == cluster_id]
            group_features = {
                name: round(float(subset[name].mean()), 3)
                for name in columns
            }
            stations = []
            for record in subset.to_dict(orient="records"):
                station = {
                    key: record[key]
                    for key in (
                        "station_id", "station_name", "municipality", "current_pm25",
                        "mean_pm25", "std_pm25", "p95_pm25", "morning_mean_pm25",
                        "evening_mean_pm25", "altitude_m", "hourly_points",
                    )
                    if key in record and pd.notna(record[key])
                }
                station["pm25"] = record["current_pm25"]
                stations.append(station)
            groups.append({
                "cluster_id": int(cluster_id),
                "label": f"Perfil {cluster_id + 1} · concentración media {'más alta' if cluster_id == 0 else 'más baja' if cluster_id == distinct_labels - 1 else 'intermedia'}",
                "description": "Grupo exploratorio por concentración, variabilidad y patrón horario PM2.5; no identifica causas, fuentes ni riesgo sanitario.",
                "station_count": len(subset),
                "avg_pm25": round(float(subset["mean_pm25"].mean()), 2),
                "feature_means": group_features,
                "stations": stations,
            })

        score = None
        if 1 < distinct_labels < len(frame):
            score = round(float(silhouette_score(scaled, labels)), 3)
        return {
            "status": "available",
            "n_clusters": len(groups),
            "clusters": groups,
            "diagnostics": {
                **base["diagnostics"],
                "eligible_stations": len(frame),
                "effective_clusters": int(distinct_labels),
                "features_used": columns,
                "features_omitted": omitted,
                "imputed_values": int(np.isnan(values).sum()),
                "silhouette_score": score,
                "inertia": round(float(model.inertia_), 3),
                "validation_note": "Exploratory unsupervised grouping; silhouette is descriptive and does not establish environmental meaning.",
            },
        }
