"""Cached NASA GIBS WMTS catalog with per-product metadata for the satellite explorer.

Only verified layer identifiers from the public WMTS capabilities document are
requested. Every layer carries the units, spatial/temporal resolution and
measurement type published for the product, so the UI can never present imagery
or a model estimate as a station reading.
"""

import datetime
import threading
import time
import xml.etree.ElementTree as ET

import httpx

CAPABILITIES_URL = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/1.0.0/WMTSCapabilities.xml"

# Verified against the live WMTS capabilities document (2026-12-02).
# Order here is the order shown in the UI.
LAYER_CATALOG: dict[str, dict[str, str]] = {
    "IMERG_Precipitation_Rate_30min": {
        "variable": "precipitation_rate",
        "product": "GPM IMERG · tasa de precipitación (30 min)",
        "measurement_type": "satellite_estimate",
        "unit": "mm/h",
        "spatial_resolution": "~0.1° (~10 km)",
        "temporal_resolution": "30 min",
        "description": "Estimación satelital de tasa de lluvia; no es la lectura de un pluviómetro ni de una estación SIATA.",
    },
    "IMERG_Precipitation_Rate": {
        "variable": "precipitation_rate",
        "product": "GPM IMERG · tasa de precipitación (diaria)",
        "measurement_type": "satellite_estimate",
        "unit": "mm/h",
        "spatial_resolution": "~0.1° (~10 km)",
        "temporal_resolution": "diaria",
        "description": "Estimación satelital diaria de tasa de lluvia; no es una medición puntual.",
    },
    "MODIS_Terra_CorrectedReflectance_TrueColor": {
        "variable": "true_color",
        "product": "MODIS Terra · color verdadero",
        "measurement_type": "satellite_imagery",
        "unit": "sin unidad (RGB)",
        "spatial_resolution": "250 m",
        "temporal_resolution": "diaria",
        "description": "Imagen de reflectancia visible. Es una visualización, no un valor numérico para modelos.",
    },
    "MODIS_Aqua_CorrectedReflectance_TrueColor": {
        "variable": "true_color",
        "product": "MODIS Aqua · color verdadero",
        "measurement_type": "satellite_imagery",
        "unit": "sin unidad (RGB)",
        "spatial_resolution": "250 m",
        "temporal_resolution": "diaria",
        "description": "Imagen de reflectancia visible. Es una visualización, no un valor numérico para modelos.",
    },
    "VIIRS_NOAA20_CorrectedReflectance_TrueColor": {
        "variable": "true_color",
        "product": "VIIRS NOAA-20 · color verdadero",
        "measurement_type": "satellite_imagery",
        "unit": "sin unidad (RGB)",
        "spatial_resolution": "250 m",
        "temporal_resolution": "diaria",
        "description": "Imagen de reflectancia visible. Es una visualización, no un valor numérico para modelos.",
    },
    "VIIRS_SNPP_CorrectedReflectance_TrueColor": {
        "variable": "true_color",
        "product": "VIIRS Suomi NPP · color verdadero",
        "measurement_type": "satellite_imagery",
        "unit": "sin unidad (RGB)",
        "spatial_resolution": "250 m",
        "temporal_resolution": "diaria",
        "description": "Imagen de reflectancia visible. Puede publicarse con retraso respecto a otros productos.",
    },
    "MODIS_Terra_Land_Surface_Temp_Day": {
        "variable": "land_surface_temperature",
        "product": "MODIS Terra · temperatura de superficie (día)",
        "measurement_type": "satellite_estimate",
        "unit": "K",
        "spatial_resolution": "1 km",
        "temporal_resolution": "diaria",
        "description": "Estimación de temperatura de superficie terrestre; no es temperatura del aire de una estación.",
    },
    "MODIS_Terra_Cloud_Fraction_Day": {
        "variable": "cloud_fraction",
        "product": "MODIS Terra · fracción de nubosidad (día)",
        "measurement_type": "satellite_estimate",
        "unit": "%",
        "spatial_resolution": "1 km",
        "temporal_resolution": "diaria",
        "description": "Estimación satelital de fracción nubosa; no es una observación de estación.",
    },
}

_cache: dict | None = None
_cache_until = 0.0
_cache_lock = threading.Lock()


def get_gibs_layers(force_refresh: bool = False) -> dict:
    global _cache, _cache_until
    now = time.monotonic()
    if _cache is not None and _cache_until > now and not force_refresh:
        return _cache
    with _cache_lock:
        now = time.monotonic()
        if _cache is not None and _cache_until > now and not force_refresh:
            return _cache
        response = httpx.get(CAPABILITIES_URL, timeout=30.0, follow_redirects=True)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        namespaces = {
            "wmts": "http://www.opengis.net/wmts/1.0",
            "ows": "http://www.opengis.net/ows/1.1",
            "xlink": "http://www.w3.org/1999/xlink",
        }
        found: dict[str, dict] = {}
        for layer in root.findall(".//wmts:Layer", namespaces):
            identifier = layer.findtext("ows:Identifier", default="", namespaces=namespaces)
            if identifier not in LAYER_CATALOG:
                continue
            time_default = None
            time_ranges = []
            for dimension in layer.findall("wmts:Dimension", namespaces):
                if dimension.findtext("ows:Identifier", default="", namespaces=namespaces) != "Time":
                    continue
                time_default = dimension.findtext("wmts:Default", default=None, namespaces=namespaces)
                time_ranges = [node.text for node in dimension.findall("wmts:Value", namespaces) if node.text]
                break
            matrix_set = next((
                node.findtext("wmts:TileMatrixSet", default="", namespaces=namespaces)
                for node in layer.findall("wmts:TileMatrixSetLink", namespaces)
            ), "")
            style = layer.find("wmts:Style", namespaces)
            legend_urls = {}
            if style is not None:
                for legend in style.findall("wmts:LegendURL", namespaces):
                    role = legend.attrib.get("{http://www.w3.org/1999/xlink}role", "").rsplit("/", 1)[-1]
                    url = legend.attrib.get("{http://www.w3.org/1999/xlink}href")
                    if role in {"horizontal", "vertical"} and url:
                        legend_urls[role] = url
            if not time_default or not matrix_set:
                continue
            found[identifier] = {
                "id": identifier,
                "title": layer.findtext("ows:Title", default=identifier, namespaces=namespaces),
                "default_time": time_default,
                "time_ranges": time_ranges,
                "tile_matrix_set": matrix_set,
                "max_zoom": int(matrix_set.rsplit("Level", 1)[-1]) if "Level" in matrix_set else None,
                "formats": [node.text for node in layer.findall("wmts:Format", namespaces) if node.text],
                "legend_url": legend_urls.get("horizontal") or legend_urls.get("vertical"),
                **LAYER_CATALOG[identifier],
            }
        if not found:
            raise ValueError("NASA GIBS no devolvió ninguna de las capas verificadas solicitadas.")
        result_layers = [found[identifier] for identifier in LAYER_CATALOG if identifier in found]
        missing_layers = [identifier for identifier in LAYER_CATALOG if identifier not in found]
        _cache = {
            "provider": "NASA GIBS",
            "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "layers": result_layers,
            "missing_layers": missing_layers,
            "interpretation": "Servicio de visualización WMTS; las teselas no son registros numéricos para entrenar modelos.",
        }
        _cache_until = time.monotonic() + 900
        return _cache
