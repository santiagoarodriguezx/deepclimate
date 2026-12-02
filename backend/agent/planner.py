"""
Query Planner for Jev Agent.
Analyzes user intent and generates structured, decomposed execution plans.
Translates complex queries into ordered tool sequences.
"""

import re
from typing import Dict, Any, List


class QueryPlanner:
    def plan_query(self, query: str) -> List[Dict[str, Any]]:
        """
        Decomposes a user query into a sequence of executable tool actions.
        """
        q = query.lower()
        plan = []

        # 1. Detect Municipality
        municipalities = [
            "itagüí", "itagui", "medellín", "medellin", "bello", "envigado",
            "sabaneta", "caldas", "la estrella", "copacabana", "girardota", "barbosa"
        ]
        target_muni = None
        for m in municipalities:
            if m in q:
                target_muni = m.capitalize().replace("Itagui", "Itagüí").replace("Medellin", "Medellín")
                break

        if any(word in q for word in ["entrenamiento", "entrenar", "elegibilidad", "datos suficientes", "modelo listo"]):
            if target_muni:
                plan.append({"tool": "get_stations", "args": {"municipality": target_muni, "station_type": "air_quality"}})
            station_id = "__municipality_station__" if target_muni else "MED-PJIC"
            plan.append({
                "tool": "get_training_eligibility",
                "args": {
                    "station_id": station_id,
                    "variable_id": "PM25",
                    "horizon_hours": self._forecast_horizon(q),
                },
            })
            return plan

        if any(word in q for word in ["conector", "conectores", "catálogo", "catalogo", "fuentes de datos", "estado de las fuentes"]):
            plan.append({"tool": "get_sources", "args": {}})
            return plan

        if any(word in q for word in ["worker", "workers", "scheduler", "trabajos programados", "tareas programadas"]):
            plan.append({"tool": "get_worker_status", "args": {}})
            return plan

        if any(word in q for word in ["clustering", "cluster", "agrupamiento", "agrupamientos", "perfiles de estaciones"]):
            plan.append({"tool": "get_station_clusters", "args": {}})
            return plan

        if any(word in q for word in ["registro de modelos", "modelos entrenados", "modelos disponibles", "modelos funcionando", "rendimiento de modelos"]):
            plan.append({"tool": "get_model_registry", "args": {"limit": 20}})
            return plan

        if any(word in q for word in ["desactualiz", "frescura", "rezago", "sin datos actualizados", "fuera de línea", "offline", "sin conexión"]):
            plan.append({"tool": "get_data_freshness", "args": {"variable_id": self._observation_variable(q)}})
            return plan

        # 2. Specific intent: "algo extraño", "anomalías", "resumen valle", "cómo está el valle"
        if any(w in q for w in ["extraño", "anomalía", "anomalia", "atención", "emergencia", "pasa algo", "resumen ambiental"]):
            plan.append({"tool": "get_data_freshness", "args": {"variable_id": "PM25"}})
            plan.append({"tool": "get_active_events", "args": {}})
            plan.append({"tool": "detect_spatial_anomalies", "args": {"variable_id": "PM25"}})
            plan.append({"tool": "get_latest_by_variable", "args": {"variable_id": "rain"}})
            return plan

        # 3. Intent: Correlación / relación entre variables
        if any(w in q for w in ["correlación", "correlacion", "relación", "relacion", "lluvia y pm", "viento y pm"]):
            if target_muni:
                plan.append({"tool": "get_stations", "args": {"municipality": target_muni, "station_type": "air_quality"}})
            st_id = "__municipality_station__" if target_muni else "MED-PJIC"
            plan.append({"tool": "find_correlations", "args": {"station_id": st_id, "var_a": "rain", "var_b": "PM25", "days": 14}})
            return plan

        weather_intent = any(w in q for w in [
            "lluvia", "llover", "llov", "precipit", "temperatura", "humedad",
            "viento", "nubosidad", "clima", "meteorolog", "va a llover",
        ])
        if weather_intent and any(w in q for w in ["últim", "ultim", "históric", "histor", "comportado", "semana pasada"]):
            variable_id = self._weather_variable(q)
            plan.append({"tool": "get_regional_history", "args": {"variable_id": variable_id, "days": 7}})
            return plan

        if weather_intent:
            variable_id = self._weather_variable(q, forecast=True)
            plan.append({"tool": "get_regional_forecast", "args": {"variable_id": variable_id, "hours": 24}})
            return plan

        # 4. Intent: Pronóstico / predicción
        if any(w in q for w in ["pronóstico", "pronostico", "predecir", "predice", "mañana", "futuro"]):
            if target_muni:
                plan.append({"tool": "get_stations", "args": {"municipality": target_muni, "station_type": "air_quality"}})
            st_id = "__municipality_station__" if target_muni else "MED-PJIC"
            plan.append({"tool": "forecast_variable", "args": {"station_id": st_id, "variable_id": "PM25", "horizon_hours": 24}})
            return plan

        # 5. Intent: Calidad del aire / PM2.5 en un municipio o estación
        if target_muni:
            plan.append({"tool": "get_stations", "args": {"municipality": target_muni, "station_type": "air_quality"}})
            st_code = "__municipality_station__"
            plan.append({"tool": "get_latest_observation", "args": {"station_id": st_code, "variable_id": "PM25"}})
            plan.append({"tool": "get_time_series", "args": {"station_id": st_code, "variable_id": "PM25", "days": 7, "aggregation": "hour"}})
            plan.append({"tool": "compare_periods", "args": {"station_id": st_code, "variable_id": "PM25", "days_window": 7}})
            plan.append({"tool": "detect_anomalies", "args": {"station_id": st_code, "variable_id": "PM25", "days": 30}})
            return plan

        # 6. General status / "cómo está ahora"
        plan.append({"tool": "get_data_freshness", "args": {"variable_id": "PM25"}})
        plan.append({"tool": "get_latest_by_variable", "args": {"variable_id": "PM25"}})
        plan.append({"tool": "detect_spatial_anomalies", "args": {"variable_id": "PM25"}})
        return plan

    @staticmethod
    def _weather_variable(query: str, forecast: bool = False) -> str:
        q = query.lower()
        if any(w in q for w in ["temperatura", "temperatur", "calor", "frío", "frio"]):
            return "temperature"
        if "humedad" in q:
            return "humidity"
        if "viento" in q:
            return "wind_speed"
        if any(w in q for w in ["nubosidad", "nubes", "nublado"]):
            return "cloud_cover"
        if forecast and any(w in q for w in ["probabilidad", "va a llover", "llover", "llov"]):
            return "rain_probability"
        return "rain"

    @staticmethod
    def _forecast_horizon(query: str) -> int:
        match = re.search(r"\b(24|48|72)\s*(?:h|horas?)\b", query.lower())
        return int(match.group(1)) if match else 24

    @staticmethod
    def _observation_variable(query: str) -> str:
        q = query.lower()
        for variable in ("PM2.5", "PM2,5", "PM25"):
            if variable.lower() in q:
                return "PM25"
        if "pm10" in q:
            return "PM10"
        if any(word in q for word in ("lluvia", "llover", "precipit")):
            return "rain"
        if "viento" in q:
            return "wind_speed"
        if "temperatura" in q:
            return "temperature"
        if "humedad" in q:
            return "humidity"
        return "PM25"
