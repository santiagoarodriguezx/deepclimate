"""Deterministic, source-backed executive interpretation for the overview API."""

import datetime
import statistics


def _date(value):
    if not value:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=datetime.timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def _valid_recent(rows: list[dict], now: datetime.datetime, max_age_hours: float = 3) -> list[dict]:
    invalid = {"unvalidated_unit", "retrieval_timestamp", "extreme_value", "doubtful", "unvalidated"}
    valid = []
    for row in rows:
        observed = _date(row.get("observed_at"))
        if row.get("quality_status") in invalid or observed is None:
            continue
        age = (now - observed).total_seconds()
        if -300 <= age <= max_age_hours * 3600:
            valid.append(row)
    return valid


def _window_summary(forecasts: dict, now: datetime.datetime) -> list[dict]:
    rain_prob = forecasts.get("rain_probability") or {}
    rain = forecasts.get("rain") or {}
    temperature = forecasts.get("temperature") or {}
    summary = []
    for hours in (3, 6, 12, 24):
        end = now + datetime.timedelta(hours=hours)

        def window_points(record):
            return [point for point in record.get("forecast", []) if (stamp := _date(point.get("timestamp"))) and now - datetime.timedelta(minutes=5) < stamp <= end]

        probabilities = window_points(rain_prob)
        rain_points = window_points(rain)
        temperatures = window_points(temperature)
        total = sum(point["value"] for point in rain_points) if len(rain_points) == hours else None
        summary.append({
            "hours": hours,
            "rain_probability_max_pct": max((point["value"] for point in probabilities), default=None),
            "rain_total_mm": total,
            "rain_points": len(rain_points),
            "rain_expected_points": hours,
            "temperature_min_c": min((point["value"] for point in temperatures), default=None),
            "temperature_max_c": max((point["value"] for point in temperatures), default=None),
            "rain_source_id": rain_prob.get("source_id") if probabilities else None,
            "amount_source_id": rain.get("source_id") if rain_points else None,
            "temperature_source_id": temperature.get("source_id") if temperatures else None,
        })
    return summary


def _pm25_trend(history: dict, now: datetime.datetime) -> dict | None:
    record = history.get("PM25") or {}
    if record.get("status") != "available":
        return None
    recent = []
    for point in record.get("series", []):
        stamp = _date(point.get("timestamp"))
        if stamp and now - datetime.timedelta(hours=12) <= stamp <= now:
            recent.append({"timestamp": stamp, "value": float(point["value"]), "count": int(point.get("count") or 0)})
    recent.sort(key=lambda point: point["timestamp"])
    if len(recent) < 8:
        return None
    split = max(1, len(recent) // 2)
    previous = statistics.median(point["value"] for point in recent[:split])
    latest = statistics.median(point["value"] for point in recent[split:])
    difference = latest - previous
    threshold = max(2.0, abs(previous) * 0.1)
    direction = "increasing" if difference >= threshold else "decreasing" if difference <= -threshold else "stable"
    return {
        "direction": direction,
        "previous_median": round(previous, 2),
        "recent_median": round(latest, 2),
        "change": round(difference, 2),
        "points": len(recent),
        "source_id": record.get("source_id", "siata"),
        "source_name": record.get("source_name", "SIATA · mediana de estaciones"),
        "unit": record.get("unit", "µg/m³"),
    }


def build_executive_brief(
    *,
    observations: dict,
    regional_forecasts: dict,
    network_history: dict,
    events: list[dict],
    freshness: dict,
    generated_at: str,
) -> dict:
    """Summarize observed and model evidence without LLM generation or data substitution."""
    now = _date(generated_at) or datetime.datetime.now(datetime.timezone.utc)
    windows = _window_summary(regional_forecasts, now)
    pm25_rows = _valid_recent(observations.get("PM25", []), now)
    pm25_mean = statistics.fmean(float(row["value"]) for row in pm25_rows) if pm25_rows else None
    trend = _pm25_trend(network_history, now)
    near_rain = next((item for item in windows if item["hours"] == 3), {})
    near_probability = near_rain.get("rain_probability_max_pct")

    signals = []
    if pm25_mean is not None:
        signals.append({
            "id": "pm25_current",
            "kind": "observation",
            "title": f"PM2.5 reciente: {pm25_mean:.1f} µg/m³",
            "detail": f"Media simple de {len(pm25_rows)} estaciones con dato válido en las últimas 3 horas.",
            "source_id": "siata",
            "station_count": len(pm25_rows),
        })
    if trend:
        text = {"increasing": "en aumento", "decreasing": "a la baja", "stable": "estable"}[trend["direction"]]
        signals.append({
            "id": "pm25_trend",
            "kind": "trend",
            "title": f"La mediana de PM2.5 está {text}",
            "detail": f"{trend['previous_median']:.1f} → {trend['recent_median']:.1f} {trend['unit']} en la ventana disponible; {trend['points']} medianas horarias.",
            "source_id": trend["source_id"],
            "direction": trend["direction"],
        })
    if near_probability is not None:
        signals.append({
            "id": "regional_rain",
            "kind": "provider_forecast",
            "title": f"Probabilidad de lluvia: máximo {near_probability:.0f}% en 3 h",
            "detail": "Pronóstico de celda regional; no es una lectura SIATA ni una predicción local calibrada.",
            "source_id": near_rain.get("rain_source_id"),
        })
    for event in events[:3]:
        signals.append({
            "id": f"event_{event.get('id') or event.get('event_type')}",
            "kind": "detected_event",
            "title": event.get("title", "Evento ambiental"),
            "detail": event.get("description", "Evento detectado a partir de observaciones almacenadas."),
            "source_id": "siata",
            "severity": event.get("severity"),
        })

    total = int(freshness.get("total_stations") or 0)
    covered = len(pm25_rows)
    coverage_pct = round(covered / total * 100, 1) if total else None
    if near_probability is not None and near_probability >= 60:
        headline = "El pronóstico regional señala probabilidad elevada de lluvia próxima."
    elif trend and trend["direction"] == "increasing":
        headline = "La señal reciente de PM2.5 muestra un aumento en la red."
    elif trend and trend["direction"] == "decreasing":
        headline = "La señal reciente de PM2.5 muestra una reducción en la red."
    elif any(event.get("severity") in {"high", "critical"} for event in events):
        headline = "Hay un evento ambiental activo que requiere contexto por estación."
    elif signals:
        headline = "Lecturas y pronóstico consolidados para el Valle de Aburrá."
    else:
        headline = "Señal limitada: la red continúa recopilando evidencia reciente."

    if pm25_mean is not None:
        summary = f"SIATA reporta {pm25_mean:.1f} µg/m³ de PM2.5 como media de {covered} estaciones válidas recientes."
    else:
        summary = "No hay suficientes observaciones PM2.5 recientes y validadas para estimar una media de red."
    if near_probability is not None:
        summary += f" Open-Meteo estima una probabilidad máxima de lluvia de {near_probability:.0f}% en la próxima ventana de 3 horas."
    elif trend:
        summary += f" La tendencia horaria de la mediana de red está {trend['direction']} en la ventana analizada."

    return {
        "generated_at": now.isoformat(),
        "method": "deterministic_evidence_rules_v1",
        "headline": headline,
        "summary": summary,
        "signals": signals,
        "forecast_windows": windows,
        "pm25_trend": trend,
        "coverage": {
            "variable_id": "PM25",
            "stations_with_recent_valid_observation": covered,
            "stations_in_freshness_inventory": total,
            "coverage_pct": coverage_pct,
            "quality": "good" if coverage_pct is not None and coverage_pct >= 60 else "partial" if covered else "insufficient",
        },
        "interpretation_limits": [
            "La señal regional de pronóstico se conserva separada de las observaciones de estación.",
            "Las reglas son descriptivas y no reemplazan alertas oficiales ni juicio meteorológico.",
        ],
    }
