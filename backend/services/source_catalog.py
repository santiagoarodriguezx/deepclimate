"""Source registry: contracts and operating status are explicit and provenance-aware."""

import datetime
import os
from sqlalchemy import func, desc
from sqlalchemy.orm import Session

from backend.agent.decision import INGESTION_SOURCE_FLAGS, JevDecisionEngine
from backend.database.models import IngestionRun, RegionalDatum, SourceRun


CATALOG = [
    {
        "id": "siata",
        "name": "SIATA · estaciones del Valle de Aburrá",
        "category": "observations",
        "url": "https://siata.gov.co/data/siata_app/",
        "variables": ["PM2.5", "PM10", "meteorología", "lluvia", "nivel de quebradas"],
        "temporal_resolution": "Depende del feed; se preserva la hora del sensor cuando se publica",
        "spatial_resolution": "Estaciones con coordenadas publicadas por SIATA",
        "update_frequency": "5 min · scheduler backend",
        "latency": "Variable por feed y estación; el dashboard expone frescura observada",
        "license": "Fuente oficial; respetar términos y atribución SIATA",
        "integration": "ingested",
    },
    {
        "id": "siata_historical",
        "name": "SIATA / IDEAM · archivos históricos validados",
        "category": "historical_observations",
        "url": "https://siata.gov.co/IDEAM/",
        "variables": ["PM2.5", "PM10", "O3", "NO2", "meteorología", "lluvia"],
        "temporal_resolution": "Mensual, con la hora de cada registro",
        "spatial_resolution": "Estaciones SIATA del archivo validado",
        "update_frequency": "Un archivo pendiente por ejecución · worker diario",
        "latency": "Publicación mensual del proveedor; el checkpoint evita reprocesar archivos",
        "license": "Fuente oficial; respetar términos y atribución SIATA / IDEAM",
        "integration": "ingested",
    },
    {
        "id": "open_meteo",
        "name": "Open-Meteo · pronóstico regional Best Match",
        "category": "model_forecast",
        "url": "https://api.open-meteo.com/v1/forecast",
        "variables": ["temperatura", "humedad", "precipitación", "probabilidad de lluvia", "nubosidad", "viento", "presión"],
        "temporal_resolution": "1 h de salida API; el paso nativo puede ser mayor",
        "spatial_resolution": "Celda y modelo seleccionados por el proveedor; coordenadas devueltas en cada respuesta",
        "update_frequency": "Cada 3 h · scheduler backend",
        "latency": "Pronóstico operacional del proveedor; la inicialización exacta no viene en la respuesta consultada",
        "license": "Atribución Open-Meteo; revisar condiciones vigentes antes de uso comercial",
        "integration": "ingested",
    },
    {
        "id": "nasa_power",
        "name": "NASA POWER · análisis meteorológico diario",
        "category": "regional_analysis",
        "url": "https://power.larc.nasa.gov/api/temporal/daily/point",
        "variables": ["temperatura", "humedad", "precipitación", "radiación solar", "viento", "presión"],
        "temporal_resolution": "Diaria",
        "spatial_resolution": "Aproximadamente 0.5° × 0.625° para meteorología; celda real devuelta por NASA",
        "update_frequency": "Diaria · ventana móvil de 14 días con dos días de margen",
        "latency": "Histórico MERRA-2 mensual; GEOS-IT cercano a tiempo real con cerca de 2 días de latencia",
        "license": "NASA POWER; atribuir NASA POWER y proveedor de datos",
        "integration": "ingested",
    },
    {
        "id": "nasa_gibs",
        "name": "NASA GIBS · imágenes satelitales",
        "category": "visualization",
        "url": "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/",
        "variables": ["reflectancia visible MODIS Terra", "capas de imagen satelital"],
        "temporal_resolution": "Por producto; MODIS True Color diario",
        "spatial_resolution": "Depende del producto y nivel de zoom",
        "update_frequency": "Tiles consultados bajo demanda",
        "latency": "Fecha disponible expuesta por la dimensión temporal del producto",
        "license": "NASA Earthdata GIBS; atribución visible en el mapa",
        "integration": "visualization_only",
    },
    {
        "id": "nasa_gpm",
        "name": "NASA GPM IMERG Early · estimación satelital de precipitación",
        "category": "satellite_precipitation",
        "url": "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/IMERG_Precipitation_Rate_30min/",
        "variables": ["tasa estimada de precipitación"],
        "temporal_resolution": "30 min",
        "spatial_resolution": "0.1° × 0.1° (aprox. 10 km)",
        "update_frequency": "Visualización GIBS; producto Early con latencia nominal cercana a 4 h",
        "latency": "Aproximadamente 4 h para Early; sujeto a publicación del proveedor",
        "license": "NASA GPM; citar dataset IMERG y DOI de la versión usada",
        "integration": "visualization_only",
    },
    {
        "id": "ideam_radar",
        "name": "IDEAM · archivo de radares meteorológicos",
        "category": "radar_archive",
        "url": "https://s3-radaresideam.s3.us-east-1.amazonaws.com/",
        "variables": ["reflectividad", "velocidad radial", "variables polarimétricas en volúmenes RAW"],
        "temporal_resolution": "Volúmenes nominales cada 5 min",
        "spatial_resolution": "Volumen Level II; geometría específica por radar y barrido",
        "update_frequency": "Sondeo automático de metadatos cada 6 h",
        "latency": "Archivo histórico con aproximadamente 1 día de retraso; no se trata como radar operativo en vivo",
        "license": "CC BY 4.0 · atribución IDEAM",
        "integration": "metadata_only",
    },
    {
        "id": "ideam_socrata",
        "name": "IDEAM · estaciones hidrometeorológicas en datos.gov.co",
        "category": "observation_candidate",
        "url": "https://www.datos.gov.co/d/57sv-p2fu",
        "variables": ["precipitación", "temperatura", "humedad", "viento y otros sensores publicados"],
        "temporal_resolution": "Variable por sensor; inspección pública encontró registros de 10 min",
        "spatial_resolution": "Punto de estación reportado por el dataset",
        "update_frequency": "Dataset público; no programado para ingesta",
        "latency": "Los últimos registros visibles varían por estación y canal de transmisión",
        "license": "El catálogo Socrata declara CC BY-SA 4.0; verificar condiciones antes de redistribuir",
        "integration": "not_integrated",
        "limitation": (
            "Se confirmó un esquema con código de estación y sensor, hora de observación, valor, ubicación, "
            "descripción y unidad; el campo temporal no declara zona horaria ni estado de validación. "
            "Se conserva como candidato hasta verificar esos contratos para cada variable."
        ),
    },
    {
        "id": "copernicus_cds",
        "name": "Copernicus Climate Data Store",
        "category": "reanalysis_candidate",
        "url": "https://cds.climate.copernicus.eu/",
        "variables": ["ERA5 / ERA5-Land, sujeto a producto y licencia"],
        "temporal_resolution": "Por dataset",
        "spatial_resolution": "Por dataset; no se ha ingerido",
        "update_frequency": "No programada",
        "latency": "No medido en este proyecto",
        "license": "Revisar licencia y condiciones por dataset",
        "integration": "not_integrated",
        "limitation": "Sin cliente configurado ni credenciales CDS verificadas; no se presenta como fuente conectada.",
    },
    {
        "id": "noaa_ncei",
        "name": "NOAA NCEI · estaciones globales",
        "category": "observation_candidate",
        "url": "https://www.ncei.noaa.gov/access",
        "variables": ["Dependen de estaciones con cobertura utilizable"],
        "temporal_resolution": "Por dataset",
        "spatial_resolution": "Estaciones; no se confirmó una serie local adecuada",
        "update_frequency": "No programada",
        "latency": "No medido en este proyecto",
        "license": "Por dataset",
        "integration": "not_integrated",
        "limitation": "No se validó una estación cercana con datos horarios completos para Medellín.",
    },
    {
        "id": "nvidia_nim",
        "name": "NVIDIA NIM · inferencia hospedada por API",
        "category": "ai_explanation",
        "url": "https://docs.api.nvidia.com/nim/reference/llm-apis",
        "variables": ["Explicación de evidencia verificada"],
        "temporal_resolution": "No aplica; interpreta resultados ya consultados",
        "spatial_resolution": "No genera datos meteorológicos ni predicciones locales",
        "update_frequency": "Bajo demanda al consultar Jev",
        "latency": "Servicio remoto; depende de NVIDIA API",
        "license": "Sujeto a términos de NVIDIA API y al modelo seleccionado",
        "integration": "remote_api",
        "limitation": (
            "Solo explica evidencia del proyecto. No ejecuta pesos localmente ni sustituye modelos de pronóstico. "
            "La pregunta y la evidencia resumida se envían al servicio remoto. La API de CorrDiff cubre CONUS; "
            "la API de FourCastNet opera con muestras predefinidas y no consume la inicialización SIATA del Valle de Aburrá."
        ),
    },
    {
        "id": "nvidia_corrdiff",
        "name": "NVIDIA CorrDiff · downscaling meteorológico",
        "category": "weather_model_capability",
        "url": "https://docs.api.nvidia.com/nim/reference/nvidia-corrdiff-infer",
        "variables": ["Campos atmosféricos de superficie y niveles; esquema del modelo NIM"],
        "temporal_resolution": "Según GEFS y el modelo publicado",
        "spatial_resolution": "NIM CorrDiff US: salida HRRR de 3 km sobre CONUS",
        "update_frequency": "No programada: la API pública usa entradas de muestra predeterminadas",
        "latency": "No medida; no se ha ejecutado una inferencia regional",
        "license": "NVIDIA NIM API y términos del modelo",
        "integration": "capability_only",
        "limitation": (
            "La API hosted acepta input_id de ejemplos incorporados (0–16), no campos GEFS/ERA5 arbitrarios; "
            "el CorrDiff de NVIDIA está entrenado para CONUS/HRRR y no respalda Medellín. No se invoca ni se muestra "
            "como pronóstico local. Earth2Studio también publica un CorrDiff COSMO-ERA5 entrenado sobre Europa, "
            "incompatible con Antioquia y con infraestructura GPU de clase 80 GB; no se instala localmente. "
            "Un modelo regional requiere entrenamiento con pares de campos atmosféricos, topografía y objetivos "
            "de alta resolución de Antioquia, con validación temporal y espacial antes de cualquier publicación."
        ),
    },
    {
        "id": "model_forecasts",
        "name": "DeepClimate · pronósticos automáticos por estación",
        "category": "model_pipeline",
        "url": "https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html",
        "variables": ["PM2.5"],
        "temporal_resolution": "Experimental: 15 min, 30 min, 1 h, 3 h, 6 h, 12 h y 24 h · Ridge validado: 24 h, 48 h y 72 h",
        "spatial_resolution": "Estación SIATA con modelo validado y datos recientes",
        "update_frequency": "Cada 5 min · worker backend; entrenamiento por separado cada 6 h",
        "latency": "Se omite la predicción cuando faltan datos recientes o modelo campeón",
        "license": "Inferencia Ridge con scikit-learn; resultados atribuidos a estación y versión del modelo",
        "integration": "ingested",
        "limitation": "Los horizontes menores a 24 h usan una tendencia amortiguada o persistencia y se etiquetan como experimentales; Ridge requiere serie horaria suficiente. Las capas GIBS son solo visualización, no entrada numérica para ML.",
    },
]


def get_source_catalog(db: Session) -> dict:
    ranked_runs = db.query(
        SourceRun.id.label("id"),
        func.row_number().over(
            partition_by=SourceRun.source_id,
            order_by=(desc(SourceRun.finished_at), desc(SourceRun.id)),
        ).label("rank"),
    ).subquery()
    latest_runs = {
        run.source_id: run
        for run in db.query(SourceRun)
        .join(ranked_runs, SourceRun.id == ranked_runs.c.id)
        .filter(ranked_runs.c.rank == 1)
        .all()
    }
    counts = dict(
        db.query(RegionalDatum.source_id, func.count(RegionalDatum.id))
        .group_by(RegionalDatum.source_id).all()
    )
    last_values = dict(
        db.query(RegionalDatum.source_id, func.max(RegionalDatum.valid_at))
        .group_by(RegionalDatum.source_id).all()
    )
    historical_records, historical_files, historical_last = db.query(
        func.coalesce(func.sum(IngestionRun.records_count), 0),
        func.count(IngestionRun.id),
        func.max(IngestionRun.downloaded_at),
    ).filter(IngestionRun.status == "completed").one()

    items = []
    for item in CATALOG:
        result = dict(item)
        run_key = "ideam_radar" if item["id"] == "ideam_radar" else item["id"]
        run = latest_runs.get(run_key)
        if item["integration"] in {"ingested", "metadata_only"}:
            flag = INGESTION_SOURCE_FLAGS.get(item["id"])
            enabled = True
            if flag:
                enabled = os.getenv(flag, "true").strip().lower() not in {"0", "false", "no", "off"}
            result["enabled"] = enabled
            result["status"] = "scheduled" if enabled else "disabled"
            if run and enabled:
                result["status"] = "error" if run.status == "failed" else run.status
            if run:
                result["last_run"] = run.to_dict()
        elif item["integration"] == "visualization_only":
            result["status"] = "available"
            result["last_run"] = None
        elif item["integration"] == "remote_api":
            configured = bool(os.getenv("NVIDIA_API_KEY", "").strip())
            result["status"] = ("error" if run.status == "failed" else run.status) if run else ("configured" if configured else "not_configured")
            result["last_run"] = run.to_dict() if run else None
        elif item["integration"] == "capability_only":
            result["status"] = "domain_unsupported"
            result["last_run"] = None
            result["model_states"] = {
                "available": True,
                "configured": bool(os.getenv("NVIDIA_CORRDIFF_API_KEY", "").strip()),
                "executable_for_aburra_inputs": False,
                "executed": False,
                "validated_for_aburra": False,
            }
        else:
            result["status"] = "not_integrated"
            result["last_run"] = None
        if item["id"] == "siata":
            scan = latest_runs.get("siata_discovery")
            scan_data = scan.to_dict() if scan else None
            if scan_data and not (scan_data.get("error_message") or "").strip():
                scan_data["error_message"] = None
            result["availability_scan"] = scan_data
            result["discovery"] = (scan_data or {}).get("metadata", {}).get("sources", [])
        if item["id"] == "siata_historical":
            result["records_stored"] = int(historical_records or 0)
            result["files_processed"] = int(historical_files or 0)
            result["latest_ingested_at"] = historical_last.isoformat() if historical_last else None
            result["latest_valid_time"] = None
            items.append(result)
            continue
        result["records_stored"] = int(counts.get(item["id"], 0))
        result["latest_valid_time"] = last_values[item["id"]].isoformat() if item["id"] in last_values else None
        items.append(result)

    return {
        "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sources": items,
        "decision_provider": JevDecisionEngine.provider_status(),
    }
