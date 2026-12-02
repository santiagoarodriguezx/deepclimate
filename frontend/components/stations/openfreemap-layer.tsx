"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { maplibreGL } from "@maplibre/maplibre-gl-leaflet";
import { setWorkerUrl } from "maplibre-gl";
import { useEffect } from "react";
import { useMap } from "react-leaflet";

const DEFAULT_STYLE = "https://tiles.openfreemap.org/styles/positron";

// MapLibre GL JS 6 requires the bundler-emitted worker URL in Next.js/Turbopack.
setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());

export function OpenFreeMapLayer() {
  const map = useMap();
  useEffect(() => {
    const layer = maplibreGL({
      style: process.env.NEXT_PUBLIC_OPENFREEMAP_STYLE_URL || DEFAULT_STYLE,
      interactive: false,
    });
    layer.addTo(map);
    return () => { layer.remove(); };
  }, [map]);
  return null;
}
