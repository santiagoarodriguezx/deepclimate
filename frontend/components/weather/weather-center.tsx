"use client";

import { Droplets, Gauge, Thermometer, Wind } from "lucide-react";
import { useDashboard } from "@/lib/hooks/use-siata";
import type { Observation, RegionalForecast, RegionalHistory, SeriesPoint } from "@/lib/types";
import { formatDate, formatValue, humanLag, isRecent } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { RegionalForecastChart, TimeSeriesChart } from "@/components/charts/time-series-chart";

const INVALID_QUALITY = new Set(["unvalidated_unit", "retrieval_timestamp", "extreme_value", "doubtful", "unvalidated"]);

export function WeatherCenter() {
  const dashboard = useDashboard();
  if (dashboard.isLoading) return <LoadingState label="Cargando condiciones meteorológicas" />;
  if (dashboard.error || !dashboard.data) return <ErrorState message={dashboard.error?.message ?? "No se pudo leer el panorama meteorológico."} retry={() => void dashboard.refetch()} />;
  const data = dashboard.data;
  const readings = data.observations;
  const temperature = summarize(readings.temperature);
  const humidity = summarize(readings.humidity);
  const wind = summarize(readings.wind_speed);
  const pressure = summarize(readings.pressure);
  const rain = summarize(readings.rain, 6);

  return <div className="space-y-5">
    <PageHeading
      eyebrow="METEOROLOGÍA · VALLE DE ABURRÁ"
      title="Condiciones y pronóstico."
      description="Observaciones SIATA recientes y pronóstico regional Open-Meteo. Cada serie conserva su fuente, unidad y resolución; no se interpola donde no hay sensores."
      action={<Badge>Actualizado {formatDate(data.generated_at)}</Badge>}
    />

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Condiciones observadas">
      <Metric icon={Thermometer} label="Temperatura" reading={temperature} unit="°C" />
      <Metric icon={Droplets} label="Humedad relativa" reading={humidity} unit="%" />
      <Metric icon={Wind} label="Viento" reading={wind} unit="m/s" />
      <Metric icon={Gauge} label="Presión" reading={pressure} unit="hPa" />
    </section>

    <section className="grid gap-4 xl:grid-cols-2" aria-label="Pronóstico regional">
      <ForecastCard title="Temperatura" detail="Open-Meteo · próximo ciclo" forecast={data.regional_forecasts.temperature} />
      <ForecastCard title="Humedad relativa" detail="Open-Meteo · próximo ciclo" forecast={data.regional_forecasts.humidity} />
      <ForecastCard title="Velocidad del viento" detail="Open-Meteo · próximo ciclo" forecast={data.regional_forecasts.wind_speed} />
      <ForecastCard title="Probabilidad de precipitación" detail="Open-Meteo · próximo ciclo" forecast={data.regional_forecasts.rain_probability} />
    </section>

    <Card>
      <CardHeader>
        <div><p className="eyebrow">HISTÓRICO REGIONAL</p><h2 className="mt-1.5 text-base font-medium">Temperatura de los últimos 14 días</h2></div>
        <Badge>{historySource(data.regional_history.temperature)}</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        <HistoryChart history={data.regional_history.temperature} variable="temperature" />
        <p className="mt-2 text-[10px] leading-4 text-[var(--muted)]">{historyDetail(data.regional_history.temperature)}</p>
      </CardContent>
    </Card>

    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(280px,.6fr)]">
      <Card>
        <CardHeader><div><p className="eyebrow">PRECIPITACIÓN OBSERVADA</p><h2 className="mt-1.5 text-base font-medium">Pluviómetros de la red</h2></div><Badge>{rain.valid} lecturas recientes</Badge></CardHeader>
        <CardContent className="pt-4">
          {rain.median == null ? <EmptyState title="Sin lecturas pluviométricas recientes" detail="Las observaciones deben tener hora de medición verificada y unidad comparable; no se presentan acumulados sin intervalo." /> : <div className="space-y-3">
            <p className="text-2xl font-medium">{formatValue(rain.median)} <span className="text-sm text-[var(--muted)]">mm</span></p>
            <p className="text-[11px] leading-5 text-[var(--muted)]">Mediana de la lectura más reciente por estación. La API de SIATA no publica el intervalo de acumulación de forma homogénea, por lo que estos valores no se suman entre sí ni se comparan con pronósticos horarios.</p>
            <p className="text-[10px] text-[var(--muted)]">Cobertura {rain.valid} de {rain.total} estaciones con la variable · frescura {humanLag(data.freshness.average_lag_seconds)}.</p>
          </div>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><div><p className="eyebrow">CALIDAD DEL DATO</p><h2 className="mt-1.5 text-base font-medium">Qué está midiendo la red</h2></div><Badge>{data.freshness.stations_online}/{data.freshness.total_stations} en línea</Badge></CardHeader>
        <CardContent className="space-y-3 pt-4 text-[11px] leading-5 text-[var(--muted)]">
          <p><strong className="text-[var(--fg)]">Observación</strong> es una lectura puntual de una estación SIATA con hora y unidad registradas.</p>
          <p><strong className="text-[var(--fg)]">Pronóstico regional</strong> es una celda Open-Meteo para el valle; no es una medición de estación.</p>
          <p><strong className="text-[var(--fg)]">Bandas grises</strong> en las series indican el rango de valores por hora cuando hay más de una estación.</p>
          <p className="border-t border-[var(--line)] pt-3">Estado de frescura: {Object.entries(data.freshness.status_distribution).map(([key, value]) => `${key.replaceAll("_", " ")} ${value}`).join(" · ") || "sin clasificar"}.</p>
        </CardContent>
      </Card>
    </div>
  </div>;
}

type Summary = { median: number | null; valid: number; total: number; latest: Observation | null };

function summarize(rows: Observation[] | undefined, maxHours = 3): Summary {
  const all = rows ?? [];
  const valid = all.filter((row) => isRecent(row.observed_at, maxHours) && !INVALID_QUALITY.has(row.quality_status));
  const values = valid.map((row) => row.value).filter((value) => Number.isFinite(value));
  return {
    median: median(values),
    valid: valid.length,
    total: all.length,
    latest: valid.slice().sort((a, b) => (a.observed_at < b.observed_at ? 1 : -1))[0] ?? null,
  };
}

function median(values: number[]): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function Metric({ icon: Icon, label, reading, unit }: { icon: typeof Thermometer; label: string; reading: Summary; unit: string }) {
  return <Card><CardContent className="flex items-start justify-between gap-3 py-4">
    <div>
      <p className="text-[10px] text-[var(--muted)]">{label}</p>
      <p className="mt-2 text-xl font-medium">{reading.median == null ? "—" : formatValue(reading.median)} <span className="text-[11px] text-[var(--muted)]">{unit}</span></p>
      <p className="mt-1 text-[10px] text-[var(--muted)]">{reading.median == null ? "Sin lectura reciente válida" : `${reading.valid} estaciones · ${formatDate(reading.latest?.observed_at)}`}</p>
    </div>
    <Icon className="mt-1 size-4 text-[var(--muted)]" />
  </CardContent></Card>;
}

function ForecastCard({ title, detail, forecast }: { title: string; detail: string; forecast?: RegionalForecast }) {
  const available = forecast?.status === "available" && (forecast.forecast?.length ?? 0) > 0;
  return <Card>
    <CardHeader>
      <div><p className="eyebrow">PRONÓSTICO REGIONAL</p><h2 className="mt-1.5 text-base font-medium">{title}</h2><p className="mt-1 text-[10px] text-[var(--muted)]">{detail}</p></div>
      <Badge>{forecast?.source_name?.split(" · ")[0] ?? "Open-Meteo"}</Badge>
    </CardHeader>
    <CardContent className="pt-3">
      {available && forecast
        ? <RegionalForecastChart points={forecast.forecast} variable={forecast.variable_id ?? title} unit={forecast.unit ?? ""} />
        : <EmptyState title="Pronóstico no disponible" detail={forecast?.reason ?? "El conector no ha guardado valores para esta variable."} />}
      {available && forecast && <p className="mt-1 text-[10px] leading-4 text-[var(--muted)]">{forecast.spatial_resolution ?? "Grilla regional"}{forecast.temporal_resolution ? ` · ${forecast.temporal_resolution}` : ""} · generado {formatDate(forecast.generated_at)}</p>}
    </CardContent>
  </Card>;
}

function HistoryChart({ history, variable }: { history?: RegionalHistory; variable: string }) {
  const points: SeriesPoint[] = (history?.series ?? []).map((point) => ({ timestamp: point.timestamp, value: point.value, count: point.count }));
  return <TimeSeriesChart points={points} variable={variable} label={history?.source_name} />;
}

function historySource(history?: RegionalHistory) {
  return history?.source_name?.split(" · ")[0] ?? "Open-Meteo";
}

function historyDetail(history?: RegionalHistory) {
  if (!history) return "Sin histórico regional almacenado.";
  if (history.status !== "available") return history.reason ?? "El conector no ha guardado histórico para esta variable.";
  return `${history.spatial_resolution ?? "Grilla regional"} · ${history.temporal_resolution ?? "resolución no declarada"} · última consulta ${formatDate(history.latest_fetch_at)}.`;
}
