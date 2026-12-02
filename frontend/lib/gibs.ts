import type { GibsLayer } from "@/lib/types";
import { parseUtcDate } from "@/lib/utils";

const GIBS_TILE_ROOT = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best";

/** Extension declared by the product formats; defaults to PNG. */
export function gibsTileExtension(layer: GibsLayer): "jpg" | "png" {
  return layer.formats.some((format) => format.includes("jpeg")) ? "jpg" : "png";
}

/** WMTS tile template for the selected product and valid time. */
export function gibsTileUrl(layer: GibsLayer, frame: string): string {
  const extension = gibsTileExtension(layer);
  return `${GIBS_TILE_ROOT}/${layer.id}/default/${encodeURIComponent(frame)}/${layer.tile_matrix_set}/{z}/{y}/{x}.${extension}`;
}

function periodMs(period: string): number | null {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?$/.exec(period);
  if (!match) return null;
  const days = Number(match[1] ?? 0);
  const hours = Number(match[2] ?? 0);
  const minutes = Number(match[3] ?? 0);
  const total = ((days * 24 + hours) * 60 + minutes) * 60_000;
  return total > 0 ? total : null;
}

/**
 * Most recent valid times published by GIBS for this layer, descending.
 * Returns just the default time when the provider does not publish a parsable range.
 */
export function availableFrames(layer: GibsLayer, limit = 24): string[] {
  const end = parseUtcDate(layer.default_time)?.getTime();
  if (end == null) return [layer.default_time];
  const range = layer.time_ranges.find((entry) => {
    const [startText, endText] = entry.split("/");
    const start = parseUtcDate(startText)?.getTime();
    const bound = parseUtcDate(endText)?.getTime();
    return start != null && bound != null && start <= end && end <= bound;
  });
  if (!range) return [layer.default_time];
  const [startText, endText, period] = range.split("/");
  const start = parseUtcDate(startText)?.getTime();
  const bound = parseUtcDate(endText)?.getTime();
  const step = periodMs(period ?? "");
  if (start == null || bound == null || step == null) return [layer.default_time];
  const last = Math.min(end, bound);
  const frames: string[] = [];
  for (let time = last; time >= start && frames.length < limit; time -= step) {
    frames.push(formatFrame(time, step));
  }
  return frames.length ? frames : [layer.default_time];
}

function formatFrame(time: number, step: number): string {
  const iso = new Date(time).toISOString();
  if (step >= 24 * 60 * 60_000) return iso.slice(0, 10);
  return iso.replace(/\.000Z$/, "Z");
}
