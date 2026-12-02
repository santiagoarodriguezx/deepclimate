"use client";

import Link from "next/link";
import { ArrowRight, CircleAlert, Wind } from "lucide-react";
import { useDashboard } from "@/lib/hooks/use-siata";
import type { Observation, RegionalHistory, SeriesPoint } from "@/lib/types";
import { formatDate, formatValue, humanLag, isRecent } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { TimeSeriesChart } from "@/components/charts/time-series-chart";

const INVALID_QUALITY = new Set(["unvalidated_unit", "retrieval_timestamp", "extreme_value", "doubtful", "unvalidated"]);
const POLLUTANTS = [
  { id: "PM25", label: "PM2.5", detail: "Material particulado fino" },
  { id: "PM10", label: "PM10", detail: "Material particulado inhalable" },
  { id: "O3", label: "Ozono", detail: "Ozono troposférico" },
  { id: "NO2", label: "NO₂", detail: "Dióxido de nitrógeno" },
] as const;

export function AirQualityCenter() {
  const dashboard = useDashboard();
  if (dashboard.isLoading) return <LoadingState label="Cargando calidad del aire" />;
  if (dashboard.error || !dashboard.data) return <ErrorState message={dashboard.error?.message ?? "No se pudo leer la red de calidad del aire."} retry={() => void dashboard.refetch()} />;
  const data = dashboard.data;
  const summaries = POLLUTANTS.map((pollutant) => ({ ...pollutant, readings: validReadings(data.observations[pollutant.id]) }));
  const pm25 = data.observations.PM25 ?? [];
  const ranked = validReadings(pm25).sort((a, b) => b.value - a.value).slice(0, 12);
  const history = data.network_history.PM25;

  return <div className="space-y-5">
    <PageHeading
      eyebrow="CALIDAD DEL AIRE · RED SIATA"
      title="Qué respira el valle."
      description="Lecturas recientes de las estaciones de calidad del aire, con su hora, unidad y estado de calidad. La mediana de red no es un mapa de concentración ni una exposición personal."
      action={<Link href="/anomalies" className="inline-flex items-center gap-1.5 text-xs text-[var(--muted)] hover:text-[var(--fg)]">Ver anomalías <ArrowRight className="size-3.5" /></Link>}
    />

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Contaminantes observados">
      {summaries.map((item) => <Card key={item.id}><CardContent className="flex items-start justify-between gap-3 py-4">
        <div>
          <p className="text-[10px] text-[var(--muted)]">{item.detail}</p>
          <p className="mt-1 text-sm font-medium">{item.label}</p>
          <p className="mt-2 text-xl font-medium">{item.readings.length ? formatValue(median(item.readings.map((row) => row.value))) : "—"} <span className="text-[11px] text-[var(--muted)]">µg/m³</span></p>
          <p className="mt-1 text-[10px] text-[var(--muted)]">{item.readings.length ? `${item.readings.length} estaciones con lectura válida y reciente` : "Sin lectura reciente válida"}</p>
        </div>
        <Wind className="mt-1 size-4 text-[var(--muted)]" />
      </CardContent></Card>)}
    </section>

    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,.7fr)]">
      <Card>
        <CardHeader>
          <div><p className="eyebrow">TENDENCIA DE RED</p><h2 className="mt-1.5 text-base font-medium">PM2.5 · mediana horaria de 7 días</h2></div>
          <Badge>{data.network_history.PM25?.status === "available" ? "Con datos" : "Sin datos"}</Badge>
        </CardHeader>
        <CardContent className="pt-4">
          <NetworkHistory history={history} />
          <p className="mt-2 text-[10px] leading-4 text-[var(--muted)]">{history?.spatial_resolution ?? "Mediana de estaciones con observaciones; sin interpolación espacial."}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><div><p className="eyebrow">FRESCURA</p><h2 className="mt-1.5 text-base font-medium">Estado de la red</h2></div><Badge>{data.freshness.stations_online}/{data.freshness.total_stations}</Badge></CardHeader>
        <CardContent className="space-y-3 pt-4 text-[11px] leading-5 text-[var(--muted)]">
          <p><span className="text-[var(--fg)]">{data.freshness.stations_online}</span> estaciones con PM2.5 en línea; <span className="text-[var(--fg)]">{data.freshness.stations_offline}</span> fuera de la ventana de frescura.</p>
          <p>Retraso medio de la última lectura: <span className="text-[var(--fg)]">{humanLag(data.freshness.average_lag_seconds)}</span>.</p>
          <div className="space-y-1 border-t border-[var(--line)] pt-3">
            {Object.entries(data.freshness.status_distribution).map(([status, count]) => <div key={status} className="flex items-center justify-between"><span>{status.replaceAll("_", " ")}</span><span className="font-mono text-[var(--fg)]">{count}</span></div>)}
          </div>
          <p className="border-t border-[var(--line)] pt-3">La frescura se evalúa con la marca de observación, no con la hora de descarga.</p>
        </CardContent>
      </Card>
    </div>

    <Card>
      <CardHeader>
        <div><p className="eyebrow">LECTURAS RECIENTES</p><h2 className="mt-1.5 text-base font-medium">Estaciones con mayor PM2.5</h2></div>
        <Badge>{ranked.length} estaciones</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        {ranked.length ? <div className="overflow-x-auto"><table className="data-table min-w-[640px]">
          <thead><tr><th>Estación</th><th>Municipio</th><th>PM2.5</th><th>Hora de observación</th><th>Calidad</th></tr></thead>
          <tbody>{ranked.map((row) => <tr key={`${row.station_id}-${row.observed_at}`}>
            <td><Link className="font-medium hover:underline" href={`/stations/${encodeURIComponent(row.station_id)}`}>{row.station_name ?? row.station_id}</Link><span className="mt-1 block font-mono text-[10px] text-[var(--muted)]">{row.station_id}</span></td>
            <td>{row.municipality ?? "—"}</td>
            <td className="font-mono text-xs">{formatValue(row.value)} {row.unit}</td>
            <td className="text-[11px]">{formatDate(row.observed_at)}</td>
            <td><Badge>{qualityLabel(row.quality_status)}</Badge></td>
          </tr>)}</tbody>
        </table></div> : <EmptyState title="Sin lecturas PM2.5 recientes válidas" detail="No se muestran lecturas antiguas ni de calidad no verificada como si fueran actuales." />}
      </CardContent>
    </Card>

    {data.events.length > 0 && <Card>
      <CardHeader><div><p className="eyebrow">EVENTOS ACTIVOS</p><h2 className="mt-1.5 text-base font-medium">Señales registradas por la plataforma</h2></div><Badge>{data.events.length}</Badge></CardHeader>
      <CardContent className="grid gap-2 pt-4 sm:grid-cols-2">
        {data.events.map((event) => <div key={event.id ?? `${event.event_type}-${event.detected_at}`} className="rounded-xl border border-[var(--line)] p-3.5">
          <div className="flex items-center justify-between gap-2"><p className="text-xs font-medium">{event.title}</p><Badge>{event.severity}</Badge></div>
          <p className="mt-1.5 text-[10px] leading-4 text-[var(--muted)]">{event.description}</p>
          <p className="mt-1 text-[9px] text-[var(--muted)]">{formatDate(event.detected_at)}</p>
        </div>)}
      </CardContent>
    </Card>}

    <p className="flex items-start gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-4 py-3 text-[10px] leading-5 text-[var(--muted)]"><CircleAlert className="mt-0.5 size-3.5 shrink-0" />Los promedios y medianas de red resumen estaciones con lecturas válidas y recientes; no representan a una persona ni sustituyen una estación de referencia regulatoria. Las celdas del modelo regional nunca se presentan como medición.</p>
  </div>;
}

function validReadings(rows?: Observation[]) {
  return (rows ?? []).filter((row) => isRecent(row.observed_at) && !INVALID_QUALITY.has(row.quality_status));
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function qualityLabel(value: string) {
  return ({ good: "Verificada", retrieval_timestamp: "Hora de captura", unvalidated_unit: "Unidad sin validar", extreme_value: "Valor extremo", doubtful: "Dudosa" } as Record<string, string>)[value] ?? value;
}

function NetworkHistory({ history }: { history?: RegionalHistory }) {
  const points: SeriesPoint[] = (history?.series ?? []).map((point) => ({ timestamp: point.timestamp, value: point.value, count: point.count }));
  return <TimeSeriesChart points={points} variable="PM25" label={history?.source_name} />;
}
