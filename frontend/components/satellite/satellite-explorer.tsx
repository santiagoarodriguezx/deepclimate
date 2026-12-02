"use client";

import { useEffect, useMemo, useState } from "react";
import "leaflet/dist/leaflet.css";
import Image from "next/image";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import { CalendarClock, CloudRain, Eye, Layers3, Satellite } from "lucide-react";
import { useGibsLayers } from "@/lib/hooks/use-siata";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { PageHeading } from "@/components/dashboard/page-heading";
import { OpenFreeMapLayer } from "@/components/stations/openfreemap-layer";
import { availableFrames, gibsTileUrl } from "@/lib/gibs";
import { formatDate } from "@/lib/utils";
import type { GibsLayer, GibsLayers, Station } from "@/lib/types";

const MEASUREMENT_LABEL: Record<string, string> = {
  satellite_estimate: "Estimación satelital",
  satellite_imagery: "Imagen satelital",
};

export function SatelliteExplorer({ compact = false, stations }: { compact?: boolean; stations: Station[] }) {
  const layerQuery = useGibsLayers();
  const [tileState, setTileState] = useState<"loading" | "available" | "error">("loading");
  const [productId, setProductId] = useState<string | null>(null);
  const [frameIndex, setFrameIndex] = useState<number | null>(null);
  const [opacity, setOpacity] = useState(78);

  const located = useMemo(() => stations.filter((station) =>
    station.latitude !== null && station.longitude !== null &&
    Math.abs(station.latitude) <= 90 && Math.abs(station.longitude) <= 180,
  ), [stations]);
  const center = useMemo(() => medianCenter(located), [located]);

  if (layerQuery.isLoading) return <LoadingState />;
  if (layerQuery.error || !layerQuery.data) return <ErrorState message={layerQuery.error?.message ?? "NASA GIBS no devolvió los metadatos de sus capas."} retry={() => void layerQuery.refetch()} />;

  const layers = layerQuery.data.layers;
  const layer = layers.find((item) => item.id === productId) ?? layers[0];
  if (!layer) return <ErrorState message="La capacidades actuales de NASA GIBS no incluyen ningún producto verificado." retry={() => void layerQuery.refetch()} />;

  const frames = availableFrames(layer);
  const resolvedFrameIndex = frameIndex == null ? 0 : Math.min(frameIndex, Math.max(0, frames.length - 1));
  const frame = frames[resolvedFrameIndex] ?? layer.default_time;
  const tileUrl = gibsTileUrl(layer, frame);
  const measurement = layer.measurement_type ? MEASUREMENT_LABEL[layer.measurement_type] : "Producto satelital";

  function selectProduct(nextId: string) {
    setProductId(nextId);
    setFrameIndex(null);
    setTileState("loading");
  }

  return <div className={compact ? "" : "space-y-5"}>
    {!compact && <PageHeading eyebrow="TELEDETECCIÓN · CAPAS OFICIALES" title="Imagen satelital del área." description="Teselas NASA GIBS junto a ubicaciones SIATA verificadas. Cada producto conserva su unidad, resolución y hora de adquisición; el raster nunca se convierte en medición de estación." action={<Badge><Satellite className="size-3" /> NASA GIBS</Badge>} />}

    <Card>
      <CardHeader>
        <div>
          <p className="eyebrow">{layer.measurement_type === "satellite_imagery" ? "PRODUCTO DE IMAGEN" : "PRODUCTO DE ESTIMACIÓN"}</p>
          <h2 className="mt-1.5 text-base font-medium">{compact ? layer.product ?? layer.title : layer.product ?? layer.title}</h2>
          <p className="mt-1 text-[11px] text-[var(--muted)]">{layer.description}</p>
        </div>
        <Badge><Satellite className="size-3" /> {measurement}</Badge>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="grid gap-1 text-[10px] text-[var(--muted)]">Producto
            <select value={layer.id} onChange={(event) => selectProduct(event.target.value)} className="min-h-9 w-full rounded-md border border-[var(--line)] bg-[var(--surface)] px-2.5 text-xs text-[var(--fg)]">
              {layers.map((item) => <option key={item.id} value={item.id}>{item.product ?? item.title}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-[10px] text-[var(--muted)]">Hora válida
            <select value={String(resolvedFrameIndex)} onChange={(event) => { setFrameIndex(Number(event.target.value)); setTileState("loading"); }} className="min-h-9 w-full rounded-md border border-[var(--line)] bg-[var(--surface)] px-2.5 text-xs text-[var(--fg)]">
              {frames.map((value, index) => <option key={value} value={index}>{index === 0 ? "Más reciente · " : ""}{formatFrameLabel(value)}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-[10px] text-[var(--muted)]">Opacidad · {opacity}%
            <input aria-label="Opacidad de la capa satelital" type="range" min="15" max="100" step="5" value={opacity} onChange={(event) => setOpacity(Number(event.target.value))} className="mt-3" />
          </label>
          <div className="grid gap-1 text-[10px] text-[var(--muted)]">Procedencia
            <div className="text-[11px] leading-4 text-[var(--fg)]">NASA GIBS · {layers.length} productos verificados{layerQuery.data.missing_layers?.length ? ` · ${layerQuery.data.missing_layers.length} no disponibles` : ""}</div>
          </div>
        </div>

        <div className={`relative overflow-hidden rounded-xl border border-[var(--line)] ${compact ? "h-[330px]" : "h-[520px] sm:h-[620px]"}`}>
          <MapContainer center={center} zoom={9} minZoom={3} maxZoom={12} scrollWheelZoom className="siata-map" aria-label={`Mapa satelital NASA con estaciones SIATA: ${layer.product ?? layer.title}`}>
            <OpenFreeMapLayer />
            <TileLayer key={tileUrl} url={tileUrl} opacity={opacity / 100} maxNativeZoom={layer.max_zoom ?? 9}
              attribution="NASA GIBS / Earthdata" eventHandlers={{ load: () => setTileState("available"), tileerror: () => setTileState("error") }} />
            <MapBounds stations={located} />
            {located.map((station) => <CircleMarker key={station.id} center={[station.latitude!, station.longitude!]} radius={4} pathOptions={{ color: "#111", weight: 1, fillColor: "#fff", fillOpacity: 1 }}>
              <Popup><div className="min-w-40 space-y-1.5 text-xs"><strong className="block">{station.name}</strong><span className="block text-neutral-500">{station.municipality ?? "Valle de Aburrá"}</span><span className="block font-mono text-[10px]">{station.latitude?.toFixed(5)}, {station.longitude?.toFixed(5)}</span><span className="block text-neutral-500">La imagen no representa una lectura de esta estación.</span></div></Popup>
            </CircleMarker>)}
          </MapContainer>
          <div className="pointer-events-none absolute left-3 top-3 z-[500] flex flex-wrap gap-2">
            <Badge className="bg-[var(--surface)]/95"><span className={`size-1.5 rounded-full ${tileState === "available" ? "bg-[var(--fg)]" : tileState === "error" ? "bg-[var(--muted)]" : "animate-pulse bg-[var(--fg)]"}`} />{tileState === "available" ? "Teselas recibidas" : tileState === "error" ? "Teselas no disponibles" : "Consultando NASA GIBS"}</Badge>
            <Badge className="bg-[var(--surface)]/95">{located.length} estaciones · sin interpolación</Badge>
          </div>
          <div className="pointer-events-none absolute bottom-3 left-3 right-3 z-[500] rounded-md border border-[var(--line)] bg-[var(--surface)]/95 px-3 py-2 text-[10px] leading-4 text-[var(--muted)] sm:right-auto sm:max-w-md">
            <span className="font-medium text-[var(--fg)]">{layer.product ?? layer.title}</span>
            {layer.unit ? ` · ${layer.unit}` : ""}{layer.spatial_resolution ? ` · ${layer.spatial_resolution}` : ""}{layer.temporal_resolution ? ` · ${layer.temporal_resolution}` : ""}
            <br />Vigencia {formatFrameLabel(frame)} · {measurement.toLowerCase()}, no medición de estación
          </div>
        </div>

        <MetaGrid layer={layer} catalog={layerQuery.data} />
      </CardContent>
    </Card>

    {!compact && <div className="grid gap-3 sm:grid-cols-3">
      <ContextCard icon={CloudRain} title="La imagen no es un pluviómetro" detail="Una capa de precipitación satelital estima lluvia en una grilla; no sustituye los sensores SIATA ni se usa para entrenar modelos." />
      <ContextCard icon={CalendarClock} title="Tiempo del producto" detail={`Hora válida mostrada: ${formatFrameLabel(frame)}. GIBS publica escenas con latencia; la disponibilidad de teselas puede variar.`} />
      <ContextCard icon={Layers3} title="Solo raster de visualización" detail="Las teselas no se descargan ni se leen como datos numéricos. Para análisis cuantitativo se requiere el producto geoespacial original." />
    </div>}
  </div>;
}

function MetaGrid({ layer, catalog }: { layer: GibsLayer; catalog: GibsLayers }) {
  const rows: Array<[string, string]> = [
    ["Variable", layer.variable ?? "no declarada"],
    ["Unidad", layer.unit ?? "sin unidad"],
    ["Resolución espacial", layer.spatial_resolution ?? "publicada por NASA"],
    ["Resolución temporal", layer.temporal_resolution ?? "publicada por NASA"],
    ["Tipo de dato", layer.measurement_type === "satellite_imagery" ? "Imagen (no numérica)" : "Estimación satelital"],
    ["Proveedor", catalog.provider],
    ["Metadatos", formatFrameLabel(catalog.checked_at)],
  ];
  return <dl className="grid gap-x-6 gap-y-2 border-t border-[var(--line)] pt-3 text-[10px] sm:grid-cols-2 lg:grid-cols-4">
    {rows.map(([label, value]) => <div key={label}><dt className="text-[var(--muted)]">{label}</dt><dd className="mt-0.5 text-[var(--fg)]">{value}</dd></div>)}
    {layer.legend_url && <div className="sm:col-span-2 lg:col-span-4"><dt className="text-[var(--muted)]">Leyenda oficial</dt><dd className="mt-1"><Image src={layer.legend_url} alt={`Leyenda oficial NASA GIBS: ${layer.product ?? layer.title}`} width={520} height={64} unoptimized style={{ width: "auto", height: "auto", maxHeight: 48 }} className="max-w-full object-contain" /></dd></div>}
  </dl>;
}

function ContextCard({ icon: Icon, title, detail }: { icon: typeof Eye; title: string; detail: string }) {
  return <Card><CardContent className="flex gap-3 py-4"><Icon className="mt-0.5 size-4 shrink-0 text-[var(--muted)]" /><div><h3 className="text-xs font-medium">{title}</h3><p className="mt-1.5 text-[10px] leading-4 text-[var(--muted)]">{detail}</p></div></CardContent></Card>;
}

function formatFrameLabel(value: string): string {
  return formatDate(value, { dateStyle: "medium", timeStyle: "short" });
}

function medianCenter(stations: Station[]): [number, number] {
  if (!stations.length) return [6.2442, -75.5812];
  const median = (values: number[]) => {
    const sorted = values.slice().sort((a, b) => a - b);
    return sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0;
  };
  return [median(stations.map((station) => station.latitude!)), median(stations.map((station) => station.longitude!))];
}

function MapBounds({ stations }: { stations: Station[] }) {
  const map = useMap();
  useEffect(() => {
    if (stations.length > 1) map.fitBounds(stations.map((station) => [station.latitude!, station.longitude!]), { padding: [24, 24], maxZoom: 10 });
  }, [map, stations]);
  return null;
}
