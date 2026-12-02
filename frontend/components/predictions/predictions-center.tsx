"use client";

import { useState } from "react";
import Link from "next/link";
import { Activity, BrainCircuit, CircleAlert, Clock3 } from "lucide-react";
import { useDashboard } from "@/lib/hooks/use-siata";
import type { ForecastRun } from "@/lib/types";
import { variableMeta } from "@/lib/types";
import { formatDate, formatValue } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { ShortTermForecastPanel } from "@/components/dashboard/short-term-forecast-panel";
import { ForecastChart } from "@/components/charts/time-series-chart";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

export function PredictionsCenter() {
  const dashboard = useDashboard();
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  if (dashboard.isLoading) return <LoadingState label="Cargando pronósticos" />;
  if (dashboard.error || !dashboard.data) return <ErrorState message={dashboard.error?.message ?? "No se pudo leer el estado de los modelos."} retry={() => void dashboard.refetch()} />;
  const data = dashboard.data;
  const runs = data.model_forecasts;
  const available = runs.filter((run) => run.status === "available" && run.forecast.length > 0);
  const selected = available.find((run) => run.id === selectedRunId) ?? available[0];
  const stationName = new Map(data.stations.map((station) => [station.id, station.name]));

  return <div className="space-y-5">
    <PageHeading
      eyebrow="PREDICCIÓN · MODELOS ENTRENADOS"
      title="Pronósticos con validación."
      description="Cada horizonte se entrena y valida por separado con ventanas temporales recursivas. Los horizontes 48 y 72 h son experimentales; la plataforma no muestra bandas sin calibración."
      action={<Badge><BrainCircuit className="size-3" /> {data.models.length} modelos</Badge>}
    />

    <section className="grid gap-3 sm:grid-cols-3" aria-label="Estado de los modelos">
      <Stat label="Modelos entrenados" value={String(data.models.length)} detail="Registro persistido con métricas y partición temporal" icon={BrainCircuit} />
      <Stat label="Pronósticos disponibles" value={String(available.length)} detail={`${runs.length} ejecuciones almacenadas`} icon={Activity} />
      <Stat label="Señal de corto plazo" value={String(data.short_term_forecasts.filter((row) => row.status === "available").length)} detail="Baselines ligeros PM2.5, no probabilidades calibradas" icon={Clock3} />
    </section>

    <ShortTermForecastPanel forecasts={data.short_term_forecasts} />

    <Card>
      <CardHeader>
        <div><p className="eyebrow">PRONÓSTICO AUTOMÁTICO</p><h2 className="mt-1.5 text-base font-medium">Horizontes validados por separado</h2></div>
        {available.length > 0 ? <Select aria-label="Seleccionar pronóstico" value={String(selected?.id ?? "")} onChange={(event) => setSelectedRunId(Number(event.target.value))}>
          {available.map((run) => <option key={run.id} value={run.id}>{stationName.get(run.station_id) ?? run.station_id} · {variableMeta(run.variable_id).label} · {run.horizon_hours} h</option>)}
        </Select> : <Badge>Sin pronósticos</Badge>}
      </CardHeader>
      <CardContent className="pt-4">
        {selected ? <>
          <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-[var(--muted)]">
            <span>{stationName.get(selected.station_id) ?? selected.station_id}</span>
            <span>{variableMeta(selected.variable_id).label} · {selected.horizon_hours} h{selected.experimental ? " · experimental" : ""}</span>
            <span>Generado {formatDate(selected.generated_at)}</span>
            {selected.metrics.mae != null && <span>MAE {formatValue(selected.metrics.mae, 2)} {variableMeta(selected.variable_id).unit}</span>}
          </div>
          <ForecastChart points={selected.forecast} variable={selected.variable_id} />
          <p className="mt-2 text-[10px] leading-4 text-[var(--muted)]">Estimación puntual sin intervalo calibrado. La validación usa tres ventanas walk-forward y exige superar persistencia, seasonal naive y el campeón del mismo horizonte.</p>
        </> : <EmptyState title="Aún no hay pronósticos publicados" detail={`${runs.filter((run) => run.status !== "available").length} ejecuciones siguen pendientes o no superaron la validación. Consulta el estado por estación y horizonte; no se rebaja el mínimo para forzar resultados.`} />}
      </CardContent>
    </Card>

    <Card>
      <CardHeader><div><p className="eyebrow">EJECUCIONES RECIENTES</p><h2 className="mt-1.5 text-base font-medium">Estado por estación y horizonte</h2></div><Badge>{runs.length} filas</Badge></CardHeader>
      <CardContent className="pt-4">
        {runs.length ? <div className="overflow-x-auto"><table className="data-table min-w-[720px]">
          <thead><tr><th>Estación</th><th>Variable</th><th>Horizonte</th><th>Estado</th><th>Motivo</th><th>Generado</th></tr></thead>
          <tbody>{runs.slice(0, 60).map((run) => <tr key={run.id}>
            <td><Link className="font-medium hover:underline" href={`/stations/${encodeURIComponent(run.station_id)}`}>{stationName.get(run.station_id) ?? run.station_id}</Link></td>
            <td>{variableMeta(run.variable_id).label}</td>
            <td>{run.horizon_hours} h{run.experimental ? " · experimental" : ""}</td>
            <td><Badge>{statusLabel(run.status)}</Badge></td>
            <td className="max-w-[260px] text-[10px] text-[var(--muted)]">{run.reason ?? "—"}</td>
            <td className="text-[10px] text-[var(--muted)]">{formatDate(run.generated_at)}</td>
          </tr>)}</tbody>
        </table></div> : <EmptyState title="Sin ejecuciones de pronóstico" detail="El worker de forecasting no ha registrado ejecuciones todavía." />}
      </CardContent>
    </Card>

    <p className="flex items-start gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-4 py-3 text-[10px] leading-5 text-[var(--muted)]"><CircleAlert className="mt-0.5 size-3.5 shrink-0" />La ausencia de modelos es un problema de continuidad de datos, no una decisión de diseño. El mínimo estadístico permanece intacto; la ingesta histórica y la deduplicación son las vías para habilitar entrenamiento real.</p>
  </div>;
}

function Stat({ label, value, detail, icon: Icon }: { label: string; value: string; detail: string; icon: typeof Activity }) {
  return <Card><CardContent className="flex justify-between gap-3 py-4"><div><p className="text-xs text-[var(--muted)]">{label}</p><p className="mt-2 text-lg font-medium">{value}</p><p className="mt-1 text-[10px] text-[var(--muted)]">{detail}</p></div><Icon className="mt-1 size-4 text-[var(--muted)]" /></CardContent></Card>;
}

function statusLabel(status: ForecastRun["status"]) {
  return ({
    available: "Disponible",
    model_not_trained: "Sin modelo entrenado",
    horizon_not_validated: "Horizonte sin modelo validado",
    insufficient_data: "Datos insuficientes",
    insufficient_temporal_coverage: "Cobertura temporal insuficiente",
    baseline_not_beaten: "No supera baselines",
    candidate_rejected: "No mejora el campeón",
    evaluation_failed: "Evaluación no disponible",
    stale_data: "Datos antiguos",
    station_not_found: "Estación no encontrada",
    empty: "Sin datos",
    error: "Error",
  } as Record<string, string>)[status] ?? status;
}
