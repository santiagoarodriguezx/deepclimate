<div align="center">

# 🌦️ DeepClimate

**Inteligencia meteorológica y ambiental para Medellín y el Valle de Aburrá**

Observaciones, pronósticos, análisis y estado operativo en una plataforma con procedencia verificable.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-149ECA?style=flat-square&logo=react&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-default-003B57?style=flat-square&logo=sqlite&logoColor=white)

[Capacidades](#capacidades) · [Arquitectura](#arquitectura) · [Instalación](#requisitos-e-instalación-local) · [Documentación](#documentación-técnica)

</div>

> [!IMPORTANT]
> DeepClimate distingue **mediciones de estaciones**, **pronósticos de grilla**, **análisis regionales** y **teselas satelitales**. Cada producto conserva su fuente, tiempo válido y escala; ninguno se presenta como una observación local que no es.

| 🌐 Explorar | 📈 Analizar | 🧠 Explicar | ⚙️ Operar |
| --- | --- | --- | --- |
| Mapa SIATA, series y capas NASA GIBS. | Tendencias, anomalías y modelos PM2.5 por estación. | Jev responde con evidencia del proyecto y una explicación remota opcional. | Ingestas programadas, frescura, ejecuciones y decisiones auditables. |

## Capacidades

| Módulo | Lo que ofrece |
| --- | --- |
| **Ingesta** | Ciclos SIATA y fuentes regionales independientes, deduplicación, validación, reintentos y procedencia por ejecución. |
| **Exploración** | Mapa vectorial, estaciones, series, capas IMERG/MODIS y estado de cobertura, calidad y frescura. |
| **Análisis** | Tendencias horarias, anomalías persistidas, correlaciones y agrupamientos exploratorios. |
| **Pronósticos** | Open-Meteo regional versionado y modelo Ridge PM2.5 por estación, con horizontes 24/48/72 h evaluados por separado. |
| **Operación** | Snapshot `/api/dashboard`, workers con checkpoints y leases persistidos, salud y diagnóstico de conectores. |
| **Asistente** | Jev consulta herramientas tipadas y reglas auditables; NVIDIA NIM u OpenRouter pueden redactar una explicación remota. |

El panorama se actualiza cada minuto. Si faltan observaciones recientes, continuidad para entrenar o una fuente externa, la interfaz muestra el estado y su motivo en lugar de inventar resultados.

### Probarlo en minutos

Con Docker Compose, crea `.env` desde [`.env.example`](.env.example) y levanta los cuatro servicios:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Abre **http://127.0.0.1:3000** para la interfaz y **http://127.0.0.1:8000/docs** para la API. En macOS o Linux, usa `cp .env.example .env` en la primera línea. La [instalación local](#requisitos-e-instalación-local) y las opciones de despliegue aparecen más abajo.

## Arquitectura

### Flujo de datos

```mermaid
flowchart LR
  subgraph FUENTES[Fuentes]
    SIATA[SIATA<br/>estaciones]
    MET[Open-Meteo<br/>pronóstico]
    POWER[NASA POWER<br/>análisis]
    IDEAM[IDEAM<br/>catálogo radar]
  end
  subgraph PROCESO[Procesamiento]
    SCHED[Scheduler<br/>leases y ejecuciones]
    ING[Adaptadores<br/>normalización y calidad]
    ML[Ridge y análisis<br/>validación temporal]
  end
  DB[(SQLite / SQLAlchemy<br/>datos y procedencia)]
  API[FastAPI<br/>API y snapshot]
  WEB[Next.js<br/>interfaz]
  JEV[Jev<br/>herramientas y reglas]
  LLM[NVIDIA NIM / OpenRouter<br/>explicación opcional]
  GIBS[NASA GIBS<br/>teselas visuales]

  SCHED --> ING
  SIATA --> ING
  MET --> ING
  POWER --> ING
  IDEAM --> ING
  ING --> DB
  DB --> ML
  ML --> DB
  DB --> API
  API --> WEB
  API --> JEV
  JEV -.-> LLM
  GIBS -. visualización en navegador .-> WEB
```

La base SQLAlchemy usa SQLite por defecto. `observations` y `regional_data` mantienen escalas, tiempos válidos y procedencia separados: una celda meteorológica o un raster satelital no se fusionan como si fueran mediciones de estación. Los workers independientes comparten normalización por fuente, registro de ejecuciones, reintentos y persistencia; el endpoint `/api/dashboard` presenta todo en un mismo snapshot coherente.

En el mapa, los puntos a color corresponden a lecturas SIATA recientes y válidas; los puntos huecos identifican estaciones sin lectura actual confiable; el marcador ámbar identifica la celda regional Open-Meteo; el raster NASA se etiqueta como estimación satelital. El modo de densidad se habilita con al menos ocho lecturas recientes y dibuja halos visuales de 850 m alrededor de las estaciones. No asigna valores a los píxeles ni calcula interpolación espacial.

### Despliegue con Docker Compose

```mermaid
flowchart LR
  USER[Usuario] --> WEB[Frontend<br/>Next.js :3000]
  WEB -->|proxy /api/*| API[API<br/>FastAPI :8000]
  MIG[Migraciones<br/>Alembic] --> DB[(Volumen SQLite<br/>deepclimate_data)]
  API --> DB
  SCHED[Scheduler<br/>trabajos periódicos] --> DB
  SCHED -->|consultas| EXT[Proveedores externos]
  API -. explicación opcional .-> LLM[API de lenguaje remota]
```

Compose ejecuta migraciones, API, scheduler y frontend. API y scheduler comparten el volumen; ambos puertos publicados se enlazan a `127.0.0.1`. En desarrollo local, la API puede ejecutar workers embebidos. Esta configuración SQLite está diseñada para un scheduler y un archivo de base de datos, no para múltiples escritores distribuidos. Consulta [arquitectura](docs/architecture.md), [scheduler](docs/scheduler.md) y [despliegue](docs/deployment.md).

### Stack actual

| Capa | Tecnologías presentes en el repositorio |
| --- | --- |
| Interfaz | Next.js 16, React 19, TypeScript, Tailwind CSS 4, TanStack Query, ECharts, MapLibre GL y Leaflet. |
| API y procesos | Python 3.10+, FastAPI, Pydantic, HTTPX y scheduler con leases persistidos. |
| Datos | SQLAlchemy, SQLite por defecto y migraciones Alembic. |
| Análisis | pandas, NumPy, SciPy y scikit-learn; Ridge para pronósticos PM2.5. |
| Ejecución | Docker Compose o procesos locales; NVIDIA NIM y OpenRouter son servicios remotos opcionales. |

## Fuentes y cobertura

| Fuente | Integración | Uso y límite |
|---|---|---|
| SIATA | Ingesta automatizada | Sensores y variables presentes en los feeds verificados; algunos feeds de lluvia/nivel solo incluyen hora de captura. |
| Open-Meteo | Pronóstico horario regional, cada 3 h | Celda/modelo Best Match devuelto por el proveedor, hasta 3 días. No es pronóstico oficial SIATA. |
| NASA POWER | Datos diarios regionales | Ventana móvil con margen de publicación de 2 días; resolución meteorológica aproximada de 0.5° × 0.625°. No representa una estación local. |
| NASA GIBS / GPM IMERG Early | Teselas visuales bajo demanda | IMERG 30 min y aproximadamente 0.1°; el color de la tesela no se convierte en un valor de ML. |
| IDEAM Radar S3 | Índice de metadatos cada 6 h | Lista volúmenes disponibles en la ventana reciente. El archivo tiene retraso y no es un feed operativo de nowcasting. |
| Copernicus CDS / NOAA NCEI | No integradas | Se muestran como candidatas, sin fingir cobertura, credenciales ni series locales validadas. |

Las coordenadas de consulta regional se calculan a partir de la mediana de estaciones activas SIATA geolocalizadas. La respuesta registra las coordenadas reales de celda devueltas por cada proveedor. Si no hay al menos tres estaciones con coordenadas válidas, el conector falla con un estado visible en lugar de usar un punto inventado.

## Frontend

Next.js App Router, React, TypeScript y Tailwind CSS. El diseño usa una paleta monocromática, componentes accesibles, TanStack Query para caché y Apache ECharts/Leaflet cargados en componentes interactivos.

| Ruta | Función |
|---|---|
| `/` | Vista central con sensores, pronósticos, estaciones, mapa OpenFreeMap, capas IMERG/MODIS, tendencias SIATA, NASA POWER, conectores, eventos y métricas ML. React Query actualiza el snapshot cada 60 s. |
| `/stations/[stationId]` | Ficha opcional desde un marcador del mapa; lecturas históricas y pronósticos persistidos automáticamente. |
| `/weather`, `/air-quality`, `/predictions` | Clima, calidad del aire y pronósticos. |
| `/anomalies` | Eventos y anomalías registrados. |
| `/models` | Elegibilidad por estación/horizonte, registro de modelos y agrupamientos exploratorios. |
| `/stations` | Inventario filtrable de estaciones y acceso a fichas. |
| `/assistant` | Jev con acceso configurado, evidencia de herramientas y límites visibles. |
| `/sources` | Estado, procedencia y últimas ejecuciones de conectores. |
| `/satellite` | Capas y productos visuales NASA GIBS con vigencia publicada. |
| `/operations` | Estado operativo del scheduler, frescura y eventos. |

La capa API está en `frontend/lib/api.ts`; los hooks TanStack están en `frontend/lib/hooks/`. El proxy de Next.js envía `/api/*` al backend usando una variable de servidor. La interfaz incluye estados de carga, error y ausencia de datos; no usa métricas de relleno.

## Machine Learning y Jev

```mermaid
flowchart LR
  SERIE[PM2.5 horario<br/>validado] --> ELEG{¿Historial<br/>continuo?}
  ELEG -->|No| MOTIVO[Motivo de exclusión<br/>visible]
  ELEG -->|Sí| RIDGE[Ridge por estación<br/>y horizonte]
  RIDGE --> WALK[Validación temporal<br/>walk-forward]
  WALK --> BASE[Baselines y<br/>campeón vigente]
  BASE --> REG[Decisión auditada<br/>y pronóstico]
```

El candidato Ridge para PM2.5 por estación usa rezagos horarios 1, 2 y 24, media móvil de seis horas y ciclos diarios/semanales locales. La elegibilidad se evalúa por horizonte (24, 48 o 72 horas) con historial continuo mínimo de 336 horas de entrenamiento más tres ventanas de validación del horizonte solicitado. Se registran MAE, RMSE y sesgo; la promoción exige superar el peor baseline entre persistencia y seasonal naive, además del campeón vigente del mismo horizonte. Los horizontes 48 y 72 horas son experimentales. Los resultados son puntuales: no se publican bandas de incertidumbre sin calibración.

El screening automático revisa todas las estaciones candidatas; elegibilidad y razón de exclusión se consultan en `/api/ml/training-eligibility`. El worker persiste un modelo y un pronóstico independientes por horizonte para cada estación elegible con datos no vencidos. Si faltan datos o continuidad, conserva el estado y el motivo en lugar de fabricar una predicción. Los agrupamientos descriptivos comparan features temporales PM2.5 de siete días, con escalado, imputación mediana y diagnóstico de separación matemática; no atribuyen fuentes ni riesgos. Las correlaciones horarias usan solo horas exactas coincidentes, requieren diez pares variables y reportan valores p nominales sin corrección de autocorrelación. No existe todavía modelo de lluvia ni fusión de pronóstico externo con sensores SIATA: faltan series locales pareadas y suficientes para validación temporal sin leakage.

Las alertas temporales identifican tramos inusuales dentro de la serie reciente; no clasifican automáticamente un sensor como defectuoso. Los intervalos de confianza del pronóstico y las afirmaciones causales quedan fuera del producto mientras no haya calibración o diseño de validación apropiado.

Jev usa un motor de decisión determinista y tipado para habilitar ingestas y aceptar modelos. Typesafe no está integrado porque este repositorio no contiene SDK, URL de servicio ni contrato de petición/respuesta. Cuando `NVIDIA_API_KEY` está configurada, las explicaciones se envían a NVIDIA NIM; si no, puede usarse OpenRouter cuando tenga credenciales. Sin proveedor configurado, responde el resumen determinista de la evidencia. La clave permanece en el backend. No se instalan pesos, CUDA, PyTorch ni contenedores NIM locales. La pregunta del usuario y un resumen de evidencia se envían al proveedor remoto; no incluyas datos sensibles.

La integración NIM solo resume datos consultados por las herramientas del proyecto: no crea mediciones ni pronósticos. Cada llamada efectivamente ejecutada guarda proveedor, endpoint, modelo, dominio, entrada/salida, estado, latencia y error en `source_runs`; las API públicas solo exponen metadatos de ejecución y longitudes, no el texto privado de entrada/salida. Una clave configurada sin llamada aparece como credencial configurada, no como inferencia. Aunque NVIDIA ofrece APIs climáticas, CorrDiff está entrenado para el territorio continental de EE. UU. y la API pública de FourCastNet requiere seleccionar muestras de entrada predefinidas; no acepta la inicialización observada de SIATA para producir un pronóstico local verificable. No se usan para afirmar pronósticos para Medellín. [FourCastNet API](https://docs.api.nvidia.com/nim/reference/nvidia-fourcastnet-infer) · [CorrDiff API](https://docs.api.nvidia.com/nim/reference/nvidia-corrdiff).

### Cartografía y productos satelitales

La base cartográfica usa MapLibre GL JS con el estilo Positron de OpenFreeMap y datos OpenStreetMap. El servicio público externo puede cambiar o dejar de estar disponible; `NEXT_PUBLIC_OPENFREEMAP_STYLE_URL` permite cambiarlo por otro estilo o por una instancia propia. Autoalojar datos vectoriales PMTiles requiere almacenamiento y ancho de banda propios.

La capa IMERG ofrece la leyenda que NASA publica en WMTS, ajuste de opacidad y un selector temporal construido con los rangos declarados por GIBS; MODIS True Color usa su tiempo diario publicado. La fecha del producto se conserva como vigencia y no se describe como una observación en vivo. Los mapas de teselas son visualización: no se muestrean sus colores para entrenar modelos. [NASA GIBS WMTS y leyendas](https://nasa-gibs.github.io/gibs-api-docs/access-advanced-topics/) · [NASA IMERG](https://gpm.nasa.gov/data/imerg).

El estado actual no ofrece todavía una fuente de imágenes IDEAM georreferenciadas en un formato que el pipeline pueda ingerir y procesar, ni un endpoint de NVIDIA Vision configurado para el dominio local. El catálogo IDEAM integrado es solo de metadatos de archivo radar. Por eso no se publican detecciones de nubosidad/convección ni features de visión como si fueran resultados procesados. La disponibilidad de FourCastNet y CorrDiff se limita por sus contratos de entrada y dominio; el proyecto no descarga contenedores ni pesos de NVIDIA ni ejecuta modelos pesados localmente.

## Requisitos e instalación local

- Python 3.10+ y acceso de red a las fuentes públicas.
- Node.js compatible con Next.js 16.
- NVIDIA NIM y OpenRouter son opcionales y requieren credenciales para explicaciones remotas. NASA POWER, Open-Meteo, GIBS e IDEAM no requieren credenciales para las operaciones implementadas.
- No se requiere GPU ni runtime de deep learning local. El único modelo local actual es Ridge de scikit-learn, un baseline CPU liviano.

```powershell
uv sync --locked
Copy-Item .env.example .env
Copy-Item frontend/.env.local.example frontend/.env.local
```

Terminal 1, raíz del proyecto:

```powershell
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Para ejecutar el scheduler independiente en otra terminal, desactiva los workers embebidos en el API (`DEEPCLIMATE_EMBEDDED_WORKERS=false`) y ejecuta `uv run python -m backend.scheduler_main`. Un trabajo habilitado también puede dispararse una sola vez con la CLI manual; esta reclama y renueva el mismo lease persistente para no solaparse con el scheduler:

```powershell
uv run python -m backend.job_runner siata_historical
uv run python -m backend.job_runner automl
uv run python -m backend.job_runner model_forecasts
```

La CLI solo lista trabajos habilitados por sus variables `*_ENABLED`; las decisiones de ingesta siguen respetando la configuración y registran el resultado. El backfill permanece acotado por archivo/hojas según `.env.example`.

Abre `http://127.0.0.1:3000`; FastAPI sirve `/docs` en `http://127.0.0.1:8000/docs`. En desarrollo, el backend crea tablas nuevas al iniciar. Para producción, configura `DEEPCLIMATE_AUTO_CREATE_SCHEMA=false` y aplica las migraciones antes de iniciar los servicios. SIATA y los conectores externos se ejecutan de forma independiente; si una fuente falla, sus errores y reintentos no detienen las demás.

## Migraciones y backups SQLite

Para una base vacía:

```powershell
uv run alembic upgrade head
```

La migración inicial se niega a actuar sobre una base que ya contiene tablas. Para incorporar una base existente, primero crea un backup consistente y verifica su integridad:

```powershell
uv run python -m backend.database.backup create
uv run python -m backend.database.backup verify data/backups/<archivo>.db
```

Compara su esquema completo con `migrations/versions/` antes de marcarla como administrada por Alembic. Solo después de esa comparación, y manteniendo el backup, se puede ejecutar `uv run alembic stamp head`. Nunca ejecutes `stamp` solo para evitar el error de migración.

Restaura siempre a un archivo nuevo:

```powershell
uv run python -m backend.database.backup restore data/backups/<archivo>.db --destination data/restore/siata_intelligence.db
uv run python -m backend.database.backup verify data/restore/siata_intelligence.db
```

El comando de restauración se niega a sobrescribir un destino existente. El backup en línea admite SQLite; otros motores requieren su herramienta nativa de respaldo.

## Contenedores

Con Docker Compose instalado y `.env` creado desde `.env.example`, inicia los cuatro servicios:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api scheduler
```

El servicio de migraciones prepara la base vacía antes del API; API y scheduler comparten el volumen persistente `deepclimate_data`. El API y el frontend se enlazan solo a loopback (`127.0.0.1:8000` y `127.0.0.1:3000`). Para acceso fuera del equipo, colócalos detrás de un proxy HTTPS y aplica límites de solicitudes del agente en ese proxy.

Para apagar los servicios, ejecuta `docker compose down`. El volumen de datos se conserva. Para sacar un backup consistente desde el contenedor:

```powershell
docker compose exec api python -m backend.database.backup create
```

Las claves NVIDIA, OpenRouter y Jev se leen desde variables de entorno y no se incorporan en imágenes. Para habilitar Jev configura `DEEPCLIMATE_INTERNAL_API_KEY` con el mismo valor para backend y frontend, y define usuario y contraseña antes de iniciar sesión en la página del agente.

## Configuración

Las variables completas y valores seguros están en `.env.example` y `frontend/.env.local.example`.

Para habilitar Jev, configura una clave interna aleatoria y larga con el mismo valor en el entorno del backend y en `frontend/.env.local`. Configura además en el frontend `DEEPCLIMATE_AGENT_USERNAME`, `DEEPCLIMATE_AGENT_PASSWORD` y `DEEPCLIMATE_PUBLIC_ORIGIN` con el origen exacto de la página, incluido el puerto. En la página de Jev, usa «Iniciar sesión en Jev». Sin configuración, el acceso permanece deshabilitado. Nunca incluyas estas credenciales en variables `NEXT_PUBLIC_*` ni en Git.

Esta autenticación compartida es adecuada solo para instalaciones restringidas; no ofrece cuentas individuales, cierre de sesión fiable ni MFA. Fuera de loopback requiere HTTPS y un proxy con límites de solicitudes y protección de credenciales; mantén FastAPI accesible solo desde servicios confiables. Los límites internos son por proceso y no coordinan múltiples instancias. El acceso y el flujo de autenticación requieren validación antes de desplegar.

| Variable | Uso |
|---|---|
| `DATABASE_URL` | SQLAlchemy; por defecto SQLite local bajo `data/`. |
| `SIATA_SYNC_ENABLED`, `SIATA_SYNC_INTERVAL_SECONDS` | Ciclo SIATA, por defecto 300 s. |
| `SIATA_DISCOVERY_ENABLED`, `SIATA_DISCOVERY_INTERVAL_SECONDS` | Escaneo de endpoints, por defecto diario y con timeouts acotados. |
| `OPEN_METEO_SYNC_ENABLED`, `OPEN_METEO_SYNC_INTERVAL_SECONDS` | Pronóstico externo, por defecto 10 800 s. |
| `NASA_POWER_SYNC_ENABLED`, `NASA_POWER_SYNC_INTERVAL_SECONDS` | Análisis diario, por defecto 86 400 s. |
| `IDEAM_RADAR_CATALOG_ENABLED`, `IDEAM_RADAR_CATALOG_INTERVAL_SECONDS` | Catálogo de metadatos, por defecto 21 600 s. |
| `SIATA_AUTO_ML_ENABLED`, `SIATA_AUTO_ML_INTERVAL_SECONDS` | Selección de modelos, por defecto 21 600 s. |
| `SIATA_FORECASTS_ENABLED`, `SIATA_FORECAST_INTERVAL_SECONDS` | Persistencia automática de horizontes por estación; por defecto cada 300 s. |
| `NVIDIA_API_KEY`, `NVIDIA_MODEL` | Explicación remota con NVIDIA NIM; la API key solo se lee en el backend. Modelo por defecto: `nvidia/nemotron-3.5-bolt-e4b`. |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Proveedor remoto alternativo cuando no se configuró NVIDIA; nunca se exponen al navegador. |
| `NEXT_PUBLIC_OPENFREEMAP_STYLE_URL` | URL de estilo vectorial MapLibre. Por defecto usa OpenFreeMap Positron sin clave. |
| `SIATA_BACKEND_URL` | Destino server-side del proxy Next.js. |

Cada ciclo puede deshabilitarse con `false`. No se requieren credenciales Typesafe: el proveedor permanece señalado como no disponible hasta que exista un contrato verificable.

## API principal

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/health`, `/api/health/live`, `/api/health/ready` | Estado agregado, liveness del proceso y readiness de base de datos. |
| GET | `/api/dashboard` | Snapshot consolidado para la vista única. |
| GET | `/api/stations`, `/api/stations/{id}` | Inventario y detalle. |
| GET | `/api/observations/latest`, `/api/observations/timeseries` | Observaciones SIATA. |
| GET | `/api/freshness`, `/api/events` | Disponibilidad y eventos. |
| GET | `/api/sources`, `/api/sources/data`, `/api/sources/gibs` | Catálogo, datos regionales persistidos y metadatos disponibles de capas. |
| GET | `/api/regional/forecast`, `/api/regional/history` | Pronósticos y análisis regionales con procedencia. |
| GET | `/api/ml/models`, `/api/ml/training-eligibility`, `/api/ml/forecasts` | Modelos, cobertura por horizonte y pronósticos automáticos. |
| GET | `/api/ml/anomalies`, `/api/ml/correlations`, `/api/ml/clusters` | Anomalías, asociaciones horarias descriptivas y perfiles multivariables exploratorios. |
| GET | `/api/scheduler/status`, `/api/jev/decisions` | Leases, latidos, última corrida y decisiones auditables. |
| POST | `/api/agent/query` | Preguntas a Jev con evidencia del proyecto. |

## Documentación técnica

- [Arquitectura](docs/architecture.md) y [fuentes](docs/data-sources.md).
- [Calidad de datos](docs/data-quality.md), [ingesta](docs/ingestion.md) y [scheduler](docs/scheduler.md).
- [Machine learning](docs/machine-learning.md) y [validación de modelos](docs/model-validation.md).
- [Agente Jev](docs/jev-agent.md) y [seguridad](docs/security.md).
- [Despliegue](docs/deployment.md), [operaciones](docs/operations.md) y [backup/recuperación](docs/backup-and-recovery.md).

## Verificación

<details>
<summary><strong>Mostrar comandos de comprobación</strong></summary>

Backend, desde la raíz:

```powershell
python -m compileall -q backend tests
python -m unittest discover -s tests -v
```

Frontend, desde `frontend/`:

```powershell
npm run lint
npm run typecheck
npm run build
```

Las pruebas unitarias usan SQLite en memoria y fixtures locales. `test_platform.py` es una integración manual con fuentes externas; puede escribir datos y archivos crudos, así que no forma parte de la batería offline.

</details>

## Estructura

```text
backend/
  agent/              Jev, herramientas, políticas y APIs de explicación remota
  api/                Rutas y contratos HTTP
  database/           SQLAlchemy, modelos y persistencia
  ingestion/          Adaptadores SIATA y conectores regionales
  ml/                 Pronóstico y análisis ambiental
  services/           Scheduler, snapshot, catálogo, GIBS, AutoML y pronósticos persistidos
frontend/
  app/                Rutas, layouts y estados globales
  components/         Panorama, estaciones, mapas y visualizaciones compartidas
  lib/                Cliente API, tipos, utilidades y hooks
tests/                Pruebas unitarias offline
data/                 Base SQLite y archivos locales ignorados por Git
```

## Límites conocidos

- No hay interpolación numérica espacial: los puntos de estaciones y teselas conservan sus escalas originales. El halo de densidad es una ayuda visual de los sensores disponibles, no una estimación del espacio entre estaciones.
- Las capturas de feeds SIATA que no traen hora de observación no se presentan como tasas actuales ni se usan en análisis temporales.
- El modelo local cubre PM2.5; faltan continuidad y etiquetas meteorológicas para entrenar y evaluar un modelo de precipitación propio.
- La capa IMERG de GIBS es solo visual; la ingestión de datos cuantitativos GPM requeriría configurar acceso a productos científicos y validar su uso. NASA indica una latencia de publicación para los productos IMERG; la fecha visible del tile no equivale a tiempo real. [Latencia de visualización NASA](https://gpm.nasa.gov/data/visualization/worldview).
- Las capturas SIATA de lluvia/nivel con unidad u hora no validada no producen acumulados observados ni riesgo hidrológico. Los acumulados del panorama se etiquetan como pronóstico Open-Meteo y solo se calculan con todos los pasos horarios presentes.
- No se dispone de datos suficientes para una superficie interpolada, pronóstico local de precipitación, análisis de visión IDEAM/NVIDIA o ráfagas observadas; esos valores no se inventan.
- IDEAM se consulta como archivo de metadatos retrasado, no como radar en vivo; no se decodifican volúmenes RAW.
- Typesafe no está conectado porque el proyecto no aporta endpoint ni contrato de integración.
- La explicación NVIDIA necesita una `NVIDIA_API_KEY` válida. Sin ella, Jev usa OpenRouter si está configurado o su resumen determinista; no hay inferencia de lenguaje local.

---

<div align="center">

**DeepClimate** · Datos con contexto, modelos con validación y decisiones con procedencia.

</div>
