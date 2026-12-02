"use client";

import { useState } from "react";
import Link from "next/link";
import { Activity, CircleAlert, MapPinned, Siren } from "lucide-react";
import { useSpatialAnomalies, useStations, useTemporalAnomalies } from "@/lib/hooks/use-siata";
import type { SpatialAnomaly, TemporalAnomaly } from "@/lib/types";
import { formatDate, formatValue } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

const VARIABLES = [
  { id: "PM25", label: "PM2.5" },
  { id: "PM10", label: "PM10" },
  { id: "O3", label: "Ozono" },
  { id: "NO2", label: "NO₂" },
] as const;

export function AnomaliesCenter() {
  const [variable, setVariable] = useState<string>("PM25");
  const [station, setStation] = useState<string>("");
  const stations = useStations();
  const spatial = useSpatialAnomalies(variable);
  const temporal = useTemporalAnomalies(station, variable);

  return <div className="space-y-5">
    <PageHeading
      eyebrow="DETECCIÓN DE ANOMALÍAS"
      title="Lo que se sale del patrón."
      description="Contraste espacial entre estaciones vecinas y análisis temporal de una estación. Una anomalía estadística es una señal para revisar, no una conclusión sobre la causa."
      action={<Badge><Siren className="size-3" /> Señal estadística</Badge>}
    />

    <Card><CardContent className="grid gap-3 py-4 sm:grid-cols-2 lg:grid-cols-[220px_minmax(220px,1fr)]">
      <label className="grid gap-1 text-[10px] text-[var(--muted)]">Variable
        <Select value={variable} onChange={(event) => setVariable(event.target.value)}>{VARIABLES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</Select>
      </label>
      <label className="grid gap-1 text-[10px] text-[var(--muted)]">Estación para análisis temporal (opcional)
        <Select value={station} onChange={(event) => setStation(event.target.value)}>
          <option value="">Solo anomalías espaciales</option>
          {(stations.data ?? []).filter((item) => item.station_type === "air_quality").map((item) => <option key={item.id} value={item.id}>{item.name} · {item.municipality ?? "sin municipio"}</option>)}
        </Select>
      </label>
    </CardContent></Card>

    {spatial.isLoading ? <LoadingState label="Evaluando vecindad espacial" /> : spatial.error || !spatial.data
      ? <ErrorState message={spatial.error?.message ?? "No se pudo ejecutar la detección espacial."} retry={() => void spatial.refetch()} />
      : <div className="space-y-4">
        <section className="grid gap-3 sm:grid-cols-3" aria-label="Resumen espacial">
          <Stat icon={MapPinned} label="Estaciones evaluadas" value={String(spatial.data.stations_evaluated)} detail="Lecturas recientes y válidas con coordenadas" />
          <Stat icon={Siren} label="Anomalías espaciales" value={String(spatial.data.spatial_anomalies_count)} detail="Desviación ≥ 2.2σ frente a vecinos ≤ 12 km" />
          <Stat icon={Activity} label="Estado" value={spatial.data.status === "available" ? "Disponible" : "Datos insuficientes"} detail={spatial.data.status === "available" ? `${variableLabel(variable)} · comparación instantánea` : "Se requieren al menos 3 estaciones"} />
        </section>

        <Card>
          <CardHeader><div><p className="eyebrow">ANOMALÍAS ESPACIALES</p><h2 className="mt-1.5 text-base font-medium">Estaciones que difieren de su vecindad</h2></div><Badge>{spatial.data.anomalies.length}</Badge></CardHeader>
          <CardContent className="pt-4">
            {spatial.data.anomalies.length ? <div className="grid gap-3 xl:grid-cols-2">{spatial.data.anomalies.map((anomaly) => <SpatialCard key={anomaly.station_id} anomaly={anomaly} unit="µg/m³" />)}</div>
              : <EmptyState title={spatial.data.status === "available" ? "Sin desviaciones espaciales marcadas" : "No hay suficientes estaciones para comparar"} detail={spatial.data.status === "available" ? "Ninguna estación supera el umbral de desviación local en este instante. La ausencia de anomalías no prueba ausencia de contaminación." : "La comparación espacial requiere al menos tres estaciones con lecturas recientes y válidas."} />}
          </CardContent>
        </Card>

        {station && <Card>
          <CardHeader><div><p className="eyebrow">ANOMALÍAS TEMPORALES</p><h2 className="mt-1.5 text-base font-medium">{stations.data?.find((item) => item.id === station)?.name ?? station} · {variableLabel(variable)}</h2></div>{temporal.data && <Badge>{temporal.data.anomalies_detected_count} eventos</Badge>}</CardHeader>
          <CardContent className="pt-4">
            {temporal.isLoading ? <LoadingState label="Evaluando la serie temporal" /> : temporal.error || !temporal.data
              ? <ErrorState message={temporal.error?.message ?? "No se pudo ejecutar la detección temporal."} retry={() => void temporal.refetch()} />
              : temporal.data.status === "insufficient_data"
                ? <EmptyState title="Serie insuficiente" detail={`La estación tiene ${temporal.data.points_evaluated} puntos horarios en 30 días; se requieren al menos 10 para un análisis robusto.`} />
                : <TemporalTable anomalies={temporal.data.anomalies} unit="µg/m³" />}
          </CardContent>
        </Card>}
      </div>}

    <p className="flex items-start gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-4 py-3 text-[10px] leading-5 text-[var(--muted)]"><CircleAlert className="mt-0.5 size-3.5 shrink-0" />El detector espacial compara la lectura más reciente con la media de estaciones cercanas. El temporal combina z-score móvil, MAD robusto e Isolation Forest. Ambos son métodos de tamizaje: una anomalía puede reflejar un evento real, un fallo de sensor o una diferencia de altitud y no identifica emisiones.</p>
  </div>;
}

function SpatialCard({ anomaly, unit }: { anomaly: SpatialAnomaly; unit: string }) {
  return <article className="rounded-xl border border-[var(--line)] p-4">
    <div className="flex items-start justify-between gap-3">
      <div><p className="text-xs font-medium"><Link className="hover:underline" href={`/stations/${encodeURIComponent(anomaly.station_id)}`}>{anomaly.station_name}</Link></p><p className="mt-0.5 text-[10px] text-[var(--muted)]">{anomaly.municipality}</p></div>
      <Badge>{anomaly.direction === "higher_than_neighbors" ? "Por encima" : "Por debajo"}</Badge>
    </div>
    <p className="mt-3 text-lg font-medium">{formatValue(anomaly.value)} <span className="text-[11px] text-[var(--muted)]">{unit}</span></p>
    <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[10px] text-[var(--muted)]">
      <div><dt>Media vecina</dt><dd className="font-mono text-[var(--fg)]">{formatValue(anomaly.neighbor_mean)} {unit}</dd></div>
      <div><dt>Diferencia</dt><dd className="font-mono text-[var(--fg)]">{formatValue(anomaly.difference)} {unit}</dd></div>
      <div><dt>Desviación local</dt><dd className="font-mono text-[var(--fg)]">{formatValue(anomaly.local_deviation_score, 2)} σ</dd></div>
      <div><dt>Vecinos</dt><dd className="font-mono text-[var(--fg)]">{anomaly.neighbor_count}</dd></div>
    </dl>
    {anomaly.closest_neighbors.length > 0 && <div className="mt-3 border-t border-[var(--line)] pt-2 text-[9px] leading-4 text-[var(--muted)]">Más cercanas: {anomaly.closest_neighbors.map((neighbor) => `${neighbor.station_name} (${formatValue(neighbor.value)} a ${formatValue(neighbor.distance_km, 1)} km)`).join(" · ")}</div>}
  </article>;
}

function TemporalTable({ anomalies, unit }: { anomalies: TemporalAnomaly[]; unit: string }) {
  if (!anomalies.length) return <EmptyState title="Sin anomalías temporales" detail="La serie no presenta puntos que cumplan el consenso estadístico en el periodo evaluado." />;
  return <div className="overflow-x-auto"><table className="data-table min-w-[640px]">
    <thead><tr><th>Hora</th><th>Valor</th><th>Rango esperado</th><th>Puntaje</th><th>Dirección</th><th>Método</th></tr></thead>
    <tbody>{[...anomalies].reverse().map((item) => <tr key={`${item.timestamp}-${item.method}`}>
      <td className="text-[11px]">{formatDate(item.timestamp)}</td>
      <td className="font-mono text-xs">{formatValue(item.value)} {unit}</td>
      <td className="font-mono text-[11px]">{formatValue(item.expected_range[0])}–{formatValue(item.expected_range[1])}</td>
      <td className="font-mono text-[11px]">{formatValue(item.score, 2)}</td>
      <td><Badge>{item.direction === "high" ? "Alta" : "Baja"}</Badge></td>
      <td className="text-[9px] text-[var(--muted)]">{item.method.replaceAll("_", " ")}</td>
    </tr>)}</tbody>
  </table></div>;
}

function Stat({ icon: Icon, label, value, detail }: { icon: typeof Activity; label: string; value: string; detail: string }) {
  return <Card><CardContent className="flex justify-between gap-3 py-4"><div><p className="text-xs text-[var(--muted)]">{label}</p><p className="mt-2 text-lg font-medium">{value}</p><p className="mt-1 text-[10px] text-[var(--muted)]">{detail}</p></div><Icon className="mt-1 size-4 text-[var(--muted)]" /></CardContent></Card>;
}

function variableLabel(id: string) {
  return VARIABLES.find((item) => item.id === id)?.label ?? id;
}
