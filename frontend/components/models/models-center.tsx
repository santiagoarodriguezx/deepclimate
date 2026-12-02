"use client";

import Link from "next/link";
import { useState } from "react";
import { BrainCircuit, CircleAlert, FlaskConical, Layers3 } from "lucide-react";
import { useClusters, useDashboard, useTrainingEligibility } from "@/lib/hooks/use-siata";
import type { ClusterGroup, ModelRun } from "@/lib/types";
import { variableMeta } from "@/lib/types";
import { formatDate, formatValue } from "@/lib/utils";
import { PageHeading } from "@/components/dashboard/page-heading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

export function ModelsCenter() {
  const [stationSelection, setStationSelection] = useState("");
  const [selectedHorizon, setSelectedHorizon] = useState(24);
  const dashboard = useDashboard();
  const clusters = useClusters();
  const candidateStation = dashboard.data?.stations.find((station) => station.station_type === "air_quality")?.id ?? "";
  const selectedStation = stationSelection || candidateStation;
  const eligibility = useTrainingEligibility(selectedStation, "PM25", selectedHorizon);
  if (dashboard.isLoading) return <LoadingState label="Cargando el laboratorio de modelos" />;
  if (dashboard.error || !dashboard.data) return <ErrorState message={dashboard.error?.message ?? "No se pudo leer el registro de modelos."} retry={() => void dashboard.refetch()} />;
  const data = dashboard.data;
  const stationName = new Map(data.stations.map((station) => [station.id, station.name]));
  const runs = data.model_forecasts;
  const available = runs.filter((run) => run.status === "available").length;
  const waiting = runs.filter((run) => run.status !== "available").length;
  const airStations = data.stations.filter((station) => station.station_type === "air_quality");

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
      <Stat label="Pronósticos no disponibles" value={String(waiting)} detail="Cobertura, validación o modelo pendientes" icon={Layers3} />
      <Stat label="Agrupamientos" value={clusters.data ? String(clusters.data.n_clusters) : "—"} detail={clusters.data?.status === "available" ? "Perfiles temporales PM2.5" : "Sin datos suficientes"} icon={Layers3} />
    </section>

    <Card>
      <CardHeader><div><p className="eyebrow">REGISTRO DE MODELOS</p><h2 className="mt-1.5 text-base font-medium">Modelos con validación temporal</h2></div><Badge>{data.models.length}</Badge></CardHeader>
      <CardContent className="pt-4">
        {data.models.length ? <div className="overflow-x-auto" role="region" aria-label="Registro de modelos" tabIndex={0}><table className="data-table min-w-[1020px]">
          <thead><tr><th>Modelo</th><th>Estación</th><th>Variable</th><th>Horizonte</th><th>Ventana y features</th><th>Entrenamiento</th><th>Puntos</th><th>Métricas</th><th>Entrenado</th></tr></thead>
          <tbody>{data.models.map((model) => <tr key={model.id}>
            <td><p className="font-medium">{model.model_name}</p><p className="mt-1 text-[9px] text-[var(--muted)]">{model.model_version ? `v${model.model_version}` : "versión heredada"} · {model.validation_method ?? "sin método registrado"}</p></td>
            <td><Link className="hover:underline" href={`/stations/${encodeURIComponent(model.station_id)}`}>{stationName.get(model.station_id) ?? model.station_id}</Link></td>
            <td>{variableMeta(model.variable_id).label}</td>
            <td>{model.horizon_hours == null ? "Sin validar" : `${model.horizon_hours} h${model.horizon_hours >= 48 ? " · experimental" : ""}`}</td>
            <td className="max-w-64 text-[9px] leading-4 text-[var(--muted)]">{model.training_window_hours ? `${model.training_window_hours.toLocaleString("es-CO")} h · ` : ""}{model.features?.length ? model.features.join(", ") : "Features no registradas"}</td>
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
        <div><p className="eyebrow">ELEGIBILIDAD DE ENTRENAMIENTO</p><h2 className="mt-1.5 text-base font-medium">Requisitos por estación y horizonte</h2></div>
        <Badge>{selectedHorizon >= 48 ? "Experimental" : "Operativo"}</Badge>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1.5 text-[11px] text-[var(--muted)]" htmlFor="eligibility-station">
            Estación
            <select id="eligibility-station" value={selectedStation} onChange={(event) => setStationSelection(event.target.value)} className="min-h-10 rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 text-[var(--fg)]" disabled={!airStations.length}>
              {airStations.map((station) => <option key={station.id} value={station.id}>{station.name}</option>)}
            </select>
          </label>
          <label className="grid gap-1.5 text-[11px] text-[var(--muted)]" htmlFor="eligibility-horizon">
            Horizonte
            <select id="eligibility-horizon" value={selectedHorizon} onChange={(event) => setSelectedHorizon(Number(event.target.value))} className="min-h-10 rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 text-[var(--fg)]">
              <option value={24}>24 horas</option><option value={48}>48 horas · experimental</option><option value={72}>72 horas · experimental</option>
            </select>
          </label>
        </div>
        {eligibility.isLoading ? <LoadingState label="Calculando cobertura continua" /> : eligibility.error
          ? <ErrorState message={eligibility.error.message} retry={() => void eligibility.refetch()} />
          : eligibility.data ? <div className="rounded-xl border border-[var(--line)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2"><Badge>{eligibilityLabel(eligibility.data.status)}</Badge><span className="text-[10px] text-[var(--muted)]">{eligibility.data.available_observations} / {eligibility.data.required_observations} horas consecutivas</span></div>
            <p className="mt-2 text-xs leading-5">{eligibility.data.reason}</p>
            <p className="mt-2 text-[10px] text-[var(--muted)]">Última observación válida: {eligibility.data.last_valid_observation ? formatDate(eligibility.data.last_valid_observation) : "sin datos"} · Próxima evaluación: {formatDate(eligibility.data.next_evaluation)}</p>
          </div> : <EmptyState title="No hay estación disponible" detail="Se necesita una estación activa de calidad del aire para mostrar la elegibilidad." />}
        <p className="text-[10px] leading-4 text-[var(--muted)]">La elegibilidad mide cobertura; un resultado pendiente todavía debe superar la validación walk-forward, los dos baselines y el modelo campeón del mismo horizonte.</p>
      </CardContent>
    </Card>

    <Card>
      <CardHeader>
        <div><p className="eyebrow">AGRUPAMIENTOS EXPLORATORIOS</p><h2 className="mt-1.5 text-base font-medium">Perfiles temporales de PM2.5 por estación</h2></div>
        <Badge>{clusters.data?.status === "available" ? `${clusters.data.n_clusters} grupos` : "Sin datos"}</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        {clusters.isLoading ? <LoadingState label="Agrupando estaciones" /> : clusters.error || !clusters.data
          ? <ErrorState message={clusters.error?.message ?? "No se pudo consultar el agrupamiento."} retry={() => void clusters.refetch()} />
          : clusters.data.status !== "available" || !clusters.data.clusters.length
          ? <EmptyState title="Agrupamiento no disponible" detail={clusters.data.reason ?? "Se requieren lecturas PM2.5 recientes y válidas en varias estaciones para comparar patrones."} />
            : <div className="grid gap-3 xl:grid-cols-3">{clusters.data.clusters.map((cluster) => <ClusterCard key={cluster.cluster_id} cluster={cluster} />)}</div>}
        {clusters.data?.diagnostics && <div className="mt-4 space-y-3 border-t border-[var(--line)] pt-3">
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-[10px] text-[var(--muted)]">
            <span>Elegibles: {clusters.data.diagnostics.eligible_stations} / {clusters.data.data_diagnostics?.active_stations ?? clusters.data.diagnostics.candidate_stations}</span>
            <span>Silhouette: {clusters.data.diagnostics.silhouette_score ?? "no disponible"}</span>
            <span>Ventana: {clusters.data.data_diagnostics?.window_days ?? 7} días</span>
            <span>Resolución: {clusters.data.data_diagnostics?.temporal_resolution ?? "horaria"}</span>
            {clusters.data.diagnostics.imputed_values != null && <span>Valores imputados: {clusters.data.diagnostics.imputed_values}</span>}
          </div>
          <div className="overflow-x-auto rounded-lg border border-[var(--line)]" role="region" aria-label="Features usadas en agrupamientos" tabIndex={0}>
            <table className="data-table min-w-[420px]">
              <caption className="px-3 py-2 text-left text-[10px] text-[var(--muted)]">Features multivariables incluidas en el agrupamiento</caption>
              <thead><tr><th scope="col">Feature</th><th scope="col">Método</th></tr></thead>
              <tbody>{(clusters.data.diagnostics.features_used ?? []).map((feature) => <tr key={feature}><td>{clusterFeatureLabel(feature)}</td><td>Imputación mediana cuando falta dato · escalado estándar</td></tr>)}</tbody>
            </table>
          </div>
          <p className="text-[10px] leading-4 text-[var(--muted)]">El agrupamiento es exploratorio. La puntuación silhouette describe separación matemática; no prueba causas, fuentes ni niveles de riesgo. {clusters.data.diagnostics.validation_note}</p>
        </div>}
        <p className="mt-3 border-t border-[var(--line)] pt-3 text-[10px] leading-4 text-[var(--muted)]">El análisis resume siete días de promedios horarios, variabilidad, percentil 95, ciclos diurnos y altitud disponible. No identifica fuentes, causas ni riesgos de salud.</p>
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
    <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 border-y border-[var(--line)] py-3 text-[9px]">
      {Object.entries(cluster.feature_means).map(([feature, value]) => <div key={feature} className="flex justify-between gap-2"><dt className="text-[var(--muted)]">{clusterFeatureLabel(feature)}</dt><dd className="shrink-0 font-mono">{formatValue(value, 2)}{feature === "altitude_m" ? " m" : ""}</dd></div>)}
    </dl>
    <ul className="mt-3 space-y-1 text-[10px] text-[var(--muted)]">{cluster.stations.slice(0, 8).map((station) => <li key={station.station_id} className="flex justify-between gap-2"><span className="truncate">{station.station_name}</span><span className="shrink-0 font-mono">{formatValue(station.pm25)} µg/m³</span></li>)}</ul>
    {cluster.stations.length > 8 && <p className="mt-1 text-[9px] text-[var(--muted)]">+{cluster.stations.length - 8} estaciones</p>}
  </article>;
}

function formatMetrics(model: ModelRun) {
  const entries = Object.entries(model.metrics).filter((entry): entry is [string, number] => typeof entry[1] === "number");
  if (!entries.length) return "—";
  return entries.map(([key, value]) => `${key.toUpperCase()} ${formatValue(value, 2)}`).join(" · ");
}

function eligibilityLabel(status: string) {
  const labels: Record<string, string> = {
    training_pending: "Pendiente de evaluación estadística",
    insufficient_data: "Datos insuficientes",
    insufficient_temporal_coverage: "Cobertura temporal insuficiente",
    invalid_observation_timestamps: "Timestamps inválidos",
    evaluation_failed: "Evaluación no disponible",
  };
  return labels[status] ?? status.replaceAll("_", " ");
}

function clusterFeatureLabel(feature: string) {
  return ({
    mean_pm25: "Promedio PM2.5",
    std_pm25: "Variabilidad PM2.5",
    p95_pm25: "Percentil 95 PM2.5",
    morning_mean_pm25: "Promedio local 06–10 h",
    evening_mean_pm25: "Promedio local 16–20 h",
    altitude_m: "Altitud de estación",
  } as Record<string, string>)[feature] ?? feature;
}
