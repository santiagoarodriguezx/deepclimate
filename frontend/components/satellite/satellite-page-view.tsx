"use client";

import { SatelliteLoader } from "@/components/satellite/satellite-loader";
import { useStations } from "@/lib/hooks/use-siata";
import { LoadingState } from "@/components/ui/states";

export function SatellitePageView() {
  const stations = useStations();
  if (stations.isLoading) return <LoadingState label="Cargando estaciones para el mapa satelital" />;
  return <div className="space-y-3">
    {stations.isError && <p role="status" className="rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-[11px] text-[var(--muted)]">El inventario de estaciones no está disponible en este momento. El explorador satelital sigue operativo sin marcadores de estación.</p>}
    <SatelliteLoader stations={stations.data ?? []} />
  </div>;
}
