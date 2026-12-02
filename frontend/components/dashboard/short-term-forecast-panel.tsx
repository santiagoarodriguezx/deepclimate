"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import type { EChartsOption } from "echarts";
import { Activity, Clock3 } from "lucide-react";
import type { ShortTermForecast } from "@/lib/types";
import { formatDate, formatValue, isRecent } from "@/lib/utils";

const EChart = dynamic(() => import("echarts-for-react"), {
  ssr: false,
  loading: () => <div className="h-[235px] animate-pulse rounded-lg bg-[var(--skeleton)]" />,
});

const HORIZONS = [15, 30, 60, 180, 360, 720, 1440] as const;
const LABELS: Record<number, string> = { 15: "15 min", 30: "30 min", 60: "1 h", 180: "3 h", 360: "6 h", 720: "12 h", 1440: "24 h" };

type Summary = {
  horizon: number;
  prediction: number;
  persistence: number;
  lower: number;
  upper: number;
  stations: number;
  quality: number | null;
  generatedAt: string;
  model: string;
  evaluation: { samples: number; mae: number; persistenceMae: number | null } | null;
};

export function ShortTermForecastPanel({ forecasts }: { forecasts: ShortTermForecast[] }) {
  const dark = useDarkTheme();
  const usable = forecasts.filter((row) => row.status === "available" && row.prediction != null &&
    isRecent(row.generated_at, 2) && isRecent(row.source_observation_at, 3));
  const summaries: Summary[] = HORIZONS.flatMap((horizon) => {
    const rows = usable.filter((row) => row.horizon_minutes === horizon && row.persistence_prediction != null && row.lower != null && row.upper != null);
    if (!rows.length) return [];
    const evaluations = rows.map(evaluation).filter((value): value is NonNullable<ReturnType<typeof evaluation>> => value != null);
    const sampleCount = evaluations.reduce((sum, item) => sum + item.samples, 0);
    return [{
      horizon,
      prediction: median(rows.map((row) => row.prediction!)),
      persistence: median(rows.map((row) => row.persistence_prediction!)),
      lower: median(rows.map((row) => row.lower!)),
      upper: median(rows.map((row) => row.upper!)),
      stations: rows.length,
      quality: medianOrNull(rows.map((row) => row.quality_score).filter((value): value is number => value != null)),
      generatedAt: rows.map((row) => row.generated_at).sort().at(-1)!,
      model: rows.some((row) => row.model_name === "damped_linear_trend_v1") ? "Tendencia lineal amortiguada" : "Persistencia",
      evaluation: sampleCount ? {
        samples: sampleCount,
        mae: weightedMean(evaluations.map((item) => [item.mae, item.samples] as const)),
        persistenceMae: evaluations.every((item) => item.persistenceMae != null)
          ? weightedMean(evaluations.map((item) => [item.persistenceMae!, item.samples] as const))
          : null,
      } : null,
    }];
  });

  const ink = dark ? "#d9e9f1" : "#172a39";
  const muted = dark ? "#8ea9b9" : "#718493";
  const grid = dark ? "#1d3545" : "#e4ebef";
  const option: EChartsOption = {
    animationDuration: 280,
    grid: { left: 48, right: 22, top: 22, bottom: 36 },
    tooltip: {
      trigger: "axis",
      backgroundColor: dark ? "#102332" : "#ffffff",
      borderColor: dark ? "#294557" : "#dce5ea",
      textStyle: { color: ink, fontSize: 10 },
      valueFormatter: (value) => `${formatValue(Number(value), 1)} µg/m³`,
    },
    legend: { top: 0, right: 4, textStyle: { color: muted, fontSize: 9 }, itemWidth: 12, itemHeight: 3 },
    xAxis: { type: "category", data: summaries.map((row) => LABELS[row.horizon]), axisLabel: { color: muted, fontSize: 9 }, axisLine: { lineStyle: { color: grid } }, axisTick: { show: false } },
    yAxis: { type: "value", name: "µg/m³", nameTextStyle: { color: muted, fontSize: 9 }, axisLabel: { color: muted, fontSize: 9 }, splitLine: { lineStyle: { color: grid } } },
    series: [
      { name: "Tendencia experimental", type: "line", data: summaries.map((row) => row.prediction), smooth: .16, symbol: "circle", symbolSize: 5, lineStyle: { color: "#45c7de", width: 2.5 }, itemStyle: { color: "#45c7de" }, z: 3 },
      { name: "Persistencia", type: "line", data: summaries.map((row) => row.persistence), symbol: "none", lineStyle: { color: "#83d3a4", width: 1.5, type: "dashed" }, itemStyle: { color: "#83d3a4" } },
      { name: "Límite superior heurístico", type: "line", data: summaries.map((row) => row.upper), symbol: "none", lineStyle: { color: "#7895a6", width: 1, type: "dotted" } },
      { name: "Límite inferior heurístico", type: "line", data: summaries.map((row) => row.lower), symbol: "none", lineStyle: { color: "#7895a6", width: 1, type: "dotted" } },
    ],
  };

  return <section className="rounded-2xl border border-[var(--line)] bg-[var(--surface)]" aria-label="Pronóstico experimental de PM2.5 de corto plazo">
    <header className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5 sm:px-6 sm:pt-6">
      <div><p className="eyebrow">SIATA · BASELINES LIGEROS</p><h3 className="mt-1.5 text-base font-medium">Señal PM2.5 · corto plazo</h3><p className="mt-1 text-[10px] text-[var(--muted)]">Mediana entre estaciones con observación reciente válida</p></div>
      {summaries.length > 0 && <span className="inline-flex items-center gap-1.5 rounded-full border border-[#38aecd]/25 bg-[#38aecd]/10 px-2.5 py-1.5 text-[9px] font-medium text-[#38aecd]"><Activity className="size-3" /> Experimental</span>}
    </header>
    <div className="px-5 pb-5 pt-3 sm:px-6 sm:pb-6">
      {!summaries.length ? <div className="flex min-h-[214px] items-center gap-3 rounded-lg border border-dashed border-[var(--line)] px-4 py-5 text-xs leading-5 text-[var(--muted)]">
        <Clock3 className="size-4 shrink-0" />
        <span>{forecasts.some((row) => row.status === "collecting") ? "El último PM2.5 supera la ventana de frescura; el worker espera datos SIATA recientes." : "El worker publicará esta señal al recibir lecturas PM2.5 recientes y válidas."}</span>
      </div> : <>
        <div className="min-h-[235px]" role="img" aria-label="Comparación de tendencia experimental de PM2.5 con persistencia y banda heurística de incertidumbre">
          <EChart option={option} style={{ height: 235, width: "100%" }} notMerge lazyUpdate />
        </div>
        <div className="mt-2 overflow-x-auto rounded-lg border border-[var(--line)]">
          <table className="data-table min-w-[620px]">
            <thead><tr><th>Horizonte</th><th>Proyección mediana</th><th>Persistencia</th><th>Estaciones</th><th>Calidad señal</th></tr></thead>
            <tbody>{summaries.map((row) => <tr key={row.horizon}>
              <td className="font-medium">{LABELS[row.horizon]}</td>
              <td>{formatValue(row.prediction)} µg/m³ <span className="text-[var(--muted)]">({formatValue(row.lower)}–{formatValue(row.upper)})</span></td>
              <td>{formatValue(row.persistence)} µg/m³</td>
              <td>{row.stations}</td>
              <td>{row.quality == null ? "—" : `${formatValue(row.quality, 0)} / 100`}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[9px] text-[var(--muted)]">
          <span>{summaries[0].model} · cálculo backend {formatDate(summaries[0].generatedAt)}</span>
          <span>{summaries.some((row) => row.evaluation) ? "MAE walk-forward comparado con persistencia" : "Aún no hay pares históricos suficientes para validar MAE"}</span>
        </div>
        {summaries.some((row) => row.evaluation) && <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[9px] text-[var(--muted)]">
          {summaries.filter((row) => row.evaluation).map((row) => <span key={`eval-${row.horizon}`}>{LABELS[row.horizon]} · MAE {formatValue(row.evaluation!.mae, 2)} vs persistencia {row.evaluation!.persistenceMae == null ? "—" : formatValue(row.evaluation!.persistenceMae, 2)} · n={row.evaluation!.samples}</span>)}
        </div>}
        <p className="mt-3 border-t border-[var(--line)] pt-3 text-[9px] leading-4 text-[var(--muted)]">Los intervalos y el indicador de calidad son heurísticos, no probabilidades calibradas. La tendencia puede no superar persistencia; los horizontes Ridge entrenados se publican aparte.</p>
      </>}
    </div>
  </section>;
}

function evaluation(row: ShortTermForecast) {
  const raw = row.metrics.evaluation;
  if (!raw || typeof raw !== "object") return null;
  const metrics = raw as Record<string, unknown>;
  const samples = Number(metrics.samples);
  const mae = Number(metrics.mae);
  if (!samples || !Number.isFinite(mae)) return null;
  const persistenceMae = metrics.persistence_mae == null ? null : Number(metrics.persistence_mae);
  return { samples, mae, persistenceMae: persistenceMae != null && Number.isFinite(persistenceMae) ? persistenceMae : null };
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function medianOrNull(values: number[]) {
  return values.length ? median(values) : null;
}

function weightedMean(values: ReadonlyArray<readonly [number, number]>) {
  const total = values.reduce((sum, [, weight]) => sum + weight, 0);
  return total ? values.reduce((sum, [value, weight]) => sum + value * weight, 0) / total : 0;
}

function useDarkTheme() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    const root = document.documentElement;
    const update = () => setDark(root.dataset.theme !== "light");
    update();
    const observer = new MutationObserver(update);
    observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  return dark;
}
