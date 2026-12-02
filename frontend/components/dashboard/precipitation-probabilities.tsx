import { CloudRain, Clock3 } from "lucide-react";
import { RegionalForecastChart } from "@/components/charts/time-series-chart";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { RegionalForecast } from "@/lib/types";
import { formatDate, formatValue, parseUtcDate } from "@/lib/utils";

const HORIZONS = [15, 30, 60, 180, 360, 720, 1440] as const;
const HORIZON_LABEL: Record<number, string> = { 15: "15 min", 30: "30 min", 60: "1 h", 180: "3 h", 360: "6 h", 720: "12 h", 1440: "24 h" };

export function PrecipitationProbabilities({ probability, amount, referenceTime }: { probability: RegionalForecast; amount: RegionalForecast; referenceTime?: string }) {
  const now = parseUtcDate(referenceTime ?? probability.generated_at)?.getTime() ?? null;
  const validPoints = now == null ? [] : (probability.forecast ?? []).filter((point) => {
    const time = parseUtcDate(point.timestamp)?.getTime();
    return time != null && time >= now && time <= now + 24 * 3_600_000;
  });
  const amounts = amount.forecast ?? [];
  const windows = HORIZONS.map((minutes) => {
    if (minutes < 60 || now == null) return { minutes, probability: null, total: null, count: 0 };
    const end = now + minutes * 60_000;
    const inWindow = validPoints.filter((point) => {
      const time = parseUtcDate(point.timestamp)?.getTime();
      return time != null && time <= end;
    });
    const amountWindow = amounts.filter((point) => {
      const time = parseUtcDate(point.timestamp)?.getTime();
      return time != null && time >= now && time <= end;
    });
    const hours = minutes / 60;
    return {
      minutes,
      probability: inWindow.length ? Math.max(...inWindow.map((point) => point.value)) : null,
      total: amountWindow.length === hours ? amountWindow.reduce((sum, point) => sum + point.value, 0) : null,
      count: inWindow.length,
    };
  });

  const status = probability.status === "available" && now != null && validPoints.length > 0;
  return <Card className="min-w-0">
    <CardHeader>
      <div><p className="eyebrow">CENTRO DE PROBABILIDADES · OPEN-METEO</p><h2 className="mt-1.5 text-lg font-medium tracking-tight">¿Cuándo aumenta la posibilidad de lluvia?</h2></div>
      <Badge>{status ? "Pronóstico publicado" : "Sin pronóstico vigente"}</Badge>
    </CardHeader>
    <CardContent className="pt-2">
      {status ? <>
        <div className="flex items-center gap-2 text-[10px] text-[var(--muted)]"><CloudRain className="size-3.5 text-[#53c8df]" />Probabilidad horaria publicada por el proveedor · no acumulada entre horas</div>
        <div className="mt-2">
          <RegionalForecastChart points={validPoints} variable="rain_probability" unit="%" />
        </div>
        <div className="mt-1 overflow-x-auto rounded-lg border border-[var(--line)]">
          <table className="data-table min-w-[710px]">
            <thead><tr><th>Ventana</th><th>Máximo horario de probabilidad</th><th>Acumulado modelado</th><th>Horas válidas</th></tr></thead>
            <tbody>{windows.map((window) => <tr key={window.minutes}>
              <td className="font-medium">{HORIZON_LABEL[window.minutes]}</td>
              {window.minutes < 60 ? <>
                <td className="text-[var(--muted)]">Sin dato subhorario</td><td className="text-[var(--muted)]">No publicado</td><td>0</td>
              </> : <>
                <td>{window.probability == null ? "Sin punto válido" : `${formatValue(window.probability, 0)}%`}</td>
                <td>{window.total == null ? "Ventana incompleta" : `${formatValue(window.total, 1)} mm`}</td>
                <td>{window.count}</td>
              </>}
            </tr>)}</tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[9px] text-[var(--muted)]">
          <span>{probability.source_name ?? "Open-Meteo"} · {probability.spatial_resolution ?? "celda regional"} · resolución temporal {probability.temporal_resolution ?? "publicada por el proveedor"}</span>
          <span className="inline-flex items-center gap-1"><Clock3 className="size-3" />Inicializado {formatDate(probability.generated_at)} · horizonte visible 24 h</span>
        </div>
      </> : <div className="flex min-h-[285px] items-center rounded-lg border border-dashed border-[var(--line)] px-4 text-xs leading-5 text-[var(--muted)]">
        {probability.reason ?? "La fuente no tiene un pronóstico horario vigente para esta celda. No se interpolan probabilidades ausentes."}
      </div>}
      <p className="mt-3 border-t border-[var(--line)] pt-3 text-[9px] leading-4 text-[var(--muted)]">Los horizontes de 15 y 30 minutos no están disponibles en el producto horario actual. El valor por ventana es el máximo de probabilidad horaria publicado dentro de ella; no equivale a la probabilidad acumulada de que llueva durante todo el intervalo. Los milímetros aparecen solo si todas las horas del periodo están disponibles.</p>
    </CardContent>
  </Card>;
}
