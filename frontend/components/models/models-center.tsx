"use client";

import Link from "next/link";
import { BrainCircuit, CircleAlert, FlaskConical, Layers3 } from "lucide-react";
import { useClusters, useDashboard } from "@/lib/hooks/use-siata";
import type { ClusterGroup, ModelRun } from "@/lib/types";
import { variableMeta } from "@/lib/types";
import { formatDate, formatValue } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

export function ModelsCenter() {
  const dashboard = useDashboard();
  const clusters = useClusters();
  if (dashboard.isLoading) return <LoadingState label="Cargando el laboratorio de modelos" />;
  if (dashboard.error || !dashboard.data) return <ErrorState message={dashboard.error?.message ?? "No se pudo leer el registro de modelos."} retry={() => void dashboard.refetch()} />;
  const data = dashboard.data;
  const stationName = new Map(data.stations.map((station) => [station.id, station.name]));
  const runs = data.model_forecasts;
  const available = runs.filter((run) => run.status === "available").length;
  const waiting = runs.filter((run) => run.status === "model_not_trained").length;

  return <div className="space-y-5">
    <PageHeading
      eyebrow="LABORATORIO · MODELOS Y AGRUPAMIENTOS"
      title="Evidencia antes que promesas."
      description="Registro de modelos entrenados, estado de las ejecuciones y agrupamientos exploratorios de estaciones. Ningún modelo se promueve sin validación temporal."
      action={<Badge><FlaskConical className="size-3" /> Solo datos persistidos</Badge>}
    />

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Resumen de modelos">
      <Stat label="Modelos entrenados" value={String(data.models.length)} detail="Con partición temporal y métricas" icon={BrainCircuit} />
      <Stat label="Pronósticos disponibles" value={String(available)} detail={`${runs.length} ejecuciones evaluadas`} icon={FlaskConical} />
      <Stat label="En espera de datos" value={String(waiting)} detail="Estaciones sin serie suficiente" icon={Layers3} />
      <Stat label="Agrupamientos" value={clusters.data ? String(clusters.data.n_clusters) : "—"} detail={clusters.data?.status === "available" ? "Exploratorio, PM2.5 actual" : "Sin datos suficientes"} icon={Layers3} />
    </section>

    <Card>
      <CardHeader><div><p className="eyebrow">REGISTRO DE MODELOS</p><h2 className="mt-1.5 text-base font-medium">Modelos con validación temporal</h2></div><Badge>{data.models.length}</Badge></CardHeader>
      <CardContent className="pt-4">
        {data.models.length ? <div className="overflow-x-auto"><table className="data-table min-w-[820px]">
          <thead><tr><th>Modelo</th><th>Estación</th><th>Variable</th><th>Entrenamiento</th><th>Puntos</th><th>Métricas</th><th>Entrenado</th></tr></thead>
          <tbody>{data.models.map((model) => <tr key={model.id}>
            <td className="font-medium">{model.model_name}</td>
            <td><Link className="hover:underline" href={`/stations/${encodeURIComponent(model.station_id)}`}>{stationName.get(model.station_id) ?? model.station_id}</Link></td>
            <td>{variableMeta(model.variable_id).label}</td>
            <td className="text-[10px] text-[var(--muted)]">{formatDate(model.train_start)} → {formatDate(model.train_end)}</td>
            <td className="text-[10px]">{model.training_points} / {model.validation_points}</td>
            <td className="text-[10px]">{formatMetrics(model)}</td>
            <td className="text-[10px] text-[var(--muted)]">{formatDate(model.trained_at)}</td>
          </tr>)}</tbody>
        </table></div> : <EmptyState title="Todavía no hay modelos entrenados" detail="El screening exige una serie horaria suficiente por estación y variable. La plataforma conserva ese mínimo y reporta la brecha en lugar de entrenar con datos insuficientes." />}
        {data.models.length === 0 && <div className="mt-3 flex flex-wrap gap-2">
          <Link href="/predictions" className="text-[11px] text-[var(--muted)] underline-offset-4 hover:text-[var(--fg)] hover:underline">Ver estado de los pronósticos →</Link>
          <Link href="/sources" className="text-[11px] text-[var(--muted)] underline-offset-4 hover:text-[var(--fg)] hover:underline">Revisar continuidad de fuentes →</Link>
        </div>}
      </CardContent>
    </Card>

    <Card>
      <CardHeader>
        <div><p className="eyebrow">AGRUPAMIENTOS EXPLORATORIOS</p><h2 className="mt-1.5 text-base font-medium">Estaciones con lecturas PM2.5 similares</h2></div>
        <Badge>{clusters.data?.status === "available" ? `${clusters.data.n_clusters} grupos` : "Sin datos"}</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        {clusters.isLoading ? <LoadingState label="Agrupando estaciones" /> : clusters.error || !clusters.data
          ? <ErrorState message={clusters.error?.message ?? "No se pudo consultar el agrupamiento."} retry={() => void clusters.refetch()} />
          : clusters.data.status !== "available" || !clusters.data.clusters.length
            ? <EmptyState title="Agrupamiento no disponible" detail="Se requieren lecturas PM2.5 recientes y válidas en varias estaciones para comparar patrones." />
            : <div className="grid gap-3 xl:grid-cols-3">{clusters.data.clusters.map((cluster) => <ClusterCard key={cluster.cluster_id} cluster={cluster} />)}</div>}
        <p className="mt-3 border-t border-[var(--line)] pt-3 text-[10px] leading-4 text-[var(--muted)]">El agrupamiento usa la lectura PM2.5 más reciente por estación y describe similitud estadística; no identifica fuentes, causas ni riesgos de salud.</p>
      </CardContent>
    </Card>

    <p className="flex items-start gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-4 py-3 text-[10px] leading-5 text-[var(--muted)]"><CircleAlert className="mt-0.5 size-3.5 shrink-0" />Un modelo con métricas pobres no se publica como útil. La validación es temporal (pasado → futuro) y la promoción queda auditada; los pronósticos experimentales de corto plazo se etiquetan por separado.</p>
  </div>;
}

function Stat({ label, value, detail, icon: Icon }: { label: string; value: string; detail: string; icon: typeof BrainCircuit }) {
  return <Card><CardContent className="flex justify-between gap-3 py-4"><div><p className="text-xs text-[var(--muted)]">{label}</p><p className="mt-2 text-lg font-medium">{value}</p><p className="mt-1 text-[10px] text-[var(--muted)]">{detail}</p></div><Icon className="mt-1 size-4 text-[var(--muted)]" /></CardContent></Card>;
}

function ClusterCard({ cluster }: { cluster: ClusterGroup }) {
  return <article className="rounded-xl border border-[var(--line)] p-4">
    <div className="flex items-start justify-between gap-2"><h3 className="text-xs font-medium">{cluster.label}</h3><Badge>{cluster.station_count}</Badge></div>
    <p className="mt-2 text-lg font-medium">{formatValue(cluster.avg_pm25)} <span className="text-[11px] text-[var(--muted)]">µg/m³ PM2.5 medio</span></p>
    <ul className="mt-2 space-y-1 text-[10px] text-[var(--muted)]">{cluster.stations.slice(0, 8).map((station) => <li key={station.station_id} className="flex justify-between gap-2"><span className="truncate">{station.station_name}</span><span className="shrink-0 font-mono">{formatValue(station.pm25)}</span></li>)}</ul>
    {cluster.stations.length > 8 && <p className="mt-1 text-[9px] text-[var(--muted)]">+{cluster.stations.length - 8} estaciones</p>}
  </article>;
}

function formatMetrics(model: ModelRun) {
  const entries = Object.entries(model.metrics).filter(([, value]) => value != null);
  if (!entries.length) return "—";
  return entries.map(([key, value]) => `${key.toUpperCase()} ${formatValue(value, 2)}`).join(" · ");
}
