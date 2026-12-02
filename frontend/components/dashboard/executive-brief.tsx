import { Activity, CloudRain, Gauge, MapPin, Thermometer } from "lucide-react";
import type { ExecutiveBrief, ExecutiveForecastWindow } from "@/lib/types";
import { formatDate, formatValue } from "@/lib/utils";

export function ExecutiveBriefPanel({ brief }: { brief: ExecutiveBrief }) {
  const windows = brief.forecast_windows.filter((window) =>
    window.rain_probability_max_pct != null || window.rain_total_mm != null || window.temperature_min_c != null,
  );
  const coverage = brief.coverage;

  return <section className="relative overflow-hidden rounded-2xl border border-[#234158] bg-[#0a1b2b] text-[#e8f3fa] shadow-[0_18px_55px_rgba(2,13,23,.16)]" aria-label="Análisis ejecutivo generado desde datos observados">
    <div className="pointer-events-none absolute -right-16 -top-36 size-[420px] rounded-full border border-[#39b9d8]/10" />
    <div className="pointer-events-none absolute -right-4 -top-24 size-[300px] rounded-full border border-[#39b9d8]/10" />
    <div className="relative grid gap-8 p-5 sm:p-7 xl:grid-cols-[minmax(0,1fr)_260px] xl:p-9">
      <div>
        <div className="flex flex-wrap items-center gap-2 text-[10px] font-medium uppercase tracking-[.18em] text-[#8ca9bb]">
          <MapPin className="size-3.5 text-[#46c7df]" /> Valle de Aburrá <span className="text-[#426074]">/</span> lectura automática
          <span className="ml-1 inline-flex items-center gap-1.5 rounded-full border border-[#41c3aa]/25 bg-[#41c3aa]/10 px-2 py-1 normal-case tracking-normal text-[#79d8c1]"><span className="size-1.5 rounded-full bg-[#58d6bb]" /> Evidencia observada</span>
        </div>
        <h2 className="mt-5 max-w-4xl text-2xl font-medium leading-tight tracking-[-.035em] sm:text-[32px]">{brief.headline}</h2>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-[#b6c9d5]">{brief.summary}</p>

        {brief.signals.length > 0 && <div className="mt-6 grid gap-3 border-t border-white/10 pt-5 sm:grid-cols-2">
          {brief.signals.slice(0, 4).map((signal) => <div key={signal.id} className="min-w-0">
            <p className="flex items-center gap-2 text-xs font-medium text-[#e8f3fa]">
              {signal.kind === "provider_forecast" ? <CloudRain className="size-3.5 text-[#63c9ed]" /> : signal.kind === "trend" ? <Activity className="size-3.5 text-[#72d2ad]" /> : <Gauge className="size-3.5 text-[#f3b55a]" />}
              <span className="truncate">{signal.title}</span>
            </p>
            <p className="mt-1.5 pl-[22px] text-[10px] leading-4 text-[#8ca9bb]">{signal.detail}</p>
            <p className="mt-1 pl-[22px] text-[9px] uppercase tracking-wider text-[#628196]">{sourceLabel(signal.source_id)}</p>
          </div>)}
        </div>}
      </div>

      <aside className="flex flex-col justify-between border-t border-white/10 pt-4 xl:border-l xl:border-t-0 xl:pl-6 xl:pt-0">
        <div>
          <p className="text-[10px] uppercase tracking-[.16em] text-[#7f9daf]">Cobertura PM2.5</p>
          <p className="mt-2 text-3xl font-medium tracking-tight">{coverage.coverage_pct == null ? "Sin datos" : `${formatValue(coverage.coverage_pct, 0)}%`}</p>
          <p className="mt-1 text-[10px] text-[#8ca9bb]">{coverage.stations_with_recent_valid_observation} de {coverage.stations_in_freshness_inventory} estaciones · lectura &lt; 3 h</p>
          <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-[#42c2d7]" style={{ width: `${Math.max(0, Math.min(100, coverage.coverage_pct ?? 0))}%` }} /></div>
        </div>

        {windows.length > 0 && <div className="mt-6">
          <p className="text-[10px] uppercase tracking-[.16em] text-[#7f9daf]">Pronóstico regional</p>
          <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-3">
            {windows.map((window) => <ForecastWindow key={window.hours} window={window} />)}
          </div>
          <p className="mt-3 text-[9px] leading-4 text-[#7894a5]">Open-Meteo · celda regional · probabilidad publicada por el proveedor</p>
        </div>}

        <p className="mt-5 border-t border-white/10 pt-3 text-[9px] text-[#668397]">Actualizado {formatDate(brief.generated_at)} · reglas determinísticas · sin texto meteorológico generado por LLM</p>
      </aside>
    </div>
  </section>;
}

function ForecastWindow({ window }: { window: ExecutiveForecastWindow }) {
  const hasRainProbability = window.rain_probability_max_pct != null;
  const hasAmount = window.rain_total_mm != null;
  const hasTemperature = window.temperature_min_c != null && window.temperature_max_c != null;
  return <div className="border-l border-[#33546a] pl-2.5">
    <p className="text-[9px] uppercase tracking-wider text-[#83a1b3]">{window.hours} h</p>
    <p className="mt-1 text-sm font-medium text-[#e7f4fa]">
      {hasRainProbability ? `${formatValue(window.rain_probability_max_pct, 0)}%` : hasAmount ? `${formatValue(window.rain_total_mm)} mm` : hasTemperature ? <><Thermometer className="mr-1 inline size-3 text-[#56c9df]" />{formatValue(window.temperature_min_c)}–{formatValue(window.temperature_max_c)}°</> : "—"}
    </p>
    <p className="mt-0.5 text-[9px] text-[#7792a3]">{hasRainProbability ? "prob. máx. lluvia" : hasAmount ? "lluvia acumulada" : hasTemperature ? "temperatura" : "sin dato"}</p>
  </div>;
}

function sourceLabel(source?: string | null) {
  return ({ siata: "Fuente SIATA", open_meteo: "Modelo Open-Meteo", NASA_POWER: "NASA POWER" } as Record<string, string>)[source ?? ""] ?? source ?? "Fuente no atribuida";
}
