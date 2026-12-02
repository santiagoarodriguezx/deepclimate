# DeepClimate — informe de implementación

Fecha de corte: 2026-12-02. Rama: `feat/deepclimate-production`. Base de comparación: `wip/rediseno-oct` (`3cef039`). Este cierre registra 115 commits desde la base de respaldo, incluido el commit documental que lo acompaña.

## Resumen ejecutivo

Se recuperó el frontend, se completaron páginas de producto y documentación, se endurecieron la ingesta y el scheduler, y se ampliaron la validación ML, la trazabilidad de Jev y la observabilidad operativa. El historial quedó dividido en cambios pequeños y la rama de respaldo conserva el rediseño inicial.

El repositorio contiene el camino para operarla localmente, pero este corte no valida disponibilidad productiva: la base observada está sin ingestas desde octubre, no contiene modelos entrenados y el usuario indicó que no se ejecutaran tests. No se dispararon jobs ni se modificaron los datos para generar resultados artificiales.

## Resultados medidos

La base `data/siata_intelligence.db` se consultó en modo SQLite de solo lectura. Los valores observados fueron:

| Métrica | Resultado |
|---|---:|
| Estaciones | 465 |
| Observaciones | 7.284 |
| Modelos (`model_runs`) | 0 |
| Pronósticos históricos (`forecast_runs`) | 303 |
| Pronósticos históricos `model_not_trained` | 300 |
| Pronósticos históricos `station_not_found` | 3 |
| Nowcasts de corto horizonte persistidos | 0 |
| Productos regionales | 502 |
| Eventos ambientales | 3 |
| Ejecuciones de fuentes registradas | 7 |
| Ejecución más reciente | 2026-10-30 18:03 UTC |

Las siete ejecuciones de fuente existentes son del 30 de octubre de 2026; la base no registra actividad posterior. Por eso no se atribuyen estos datos a los cambios del repositorio ni se declara que los workers estén activos ahora.

Auditorías previamente ejecutadas en esta implementación: `npm audit` reportó cero vulnerabilidades; `uv lock --check` no pidió cambios; `pip-audit` no encontró vulnerabilidades conocidas en las dependencias Python fijadas. La búsqueda de patrones comunes de claves no encontró coincidencias en el checkout ni el historial inspeccionado. No se leyeron ni rotaron secretos; una búsqueda por patrones no es una revisión exhaustiva de todas las credenciales posibles.

No se midieron de nuevo la latencia o el tamaño de `/api/dashboard`, cantidad de consultas, throughput de inserción ni cobertura. El diagnóstico inicial citado por el plan era de unos 409 KB y unas 101 consultas de frescura; esas cifras no se presentan como medición posterior. Tampoco se midieron cobertura de tests, rendimiento, consumo de memoria ni resultados Docker/CI.

## Cambios implementados

- **Frontend:** vista satelital con capas y fechas reales, rutas meteorológica, calidad del aire, predicciones, anomalías y modelos, tema unificado, información de elegibilidad y metadatos de validación.
- **Ingesta:** scheduler independiente con leases persistentes y renovables; backfill por hojas con checkpoints; idempotencia; estado de fuentes y procedencia. Se añadieron jitter para reintentos, pacing local por host, respeto a `Retry-After` y ejecución manual bajo el mismo lease.
- **Jev:** herramientas tipadas bajo allowlist; políticas de ingesta con outcomes auditables; asociación de cada ejecución con su decisión; latencia y estado por herramienta; sanitización de errores antes de enviar evidencia a explicadores remotos.
- **ML y alertas:** requisitos por horizonte, validación walk-forward frente a baselines, registro de promoción/rechazo, detector temporal, clustering con features escaladas y correlaciones horarias alineadas. Los intervalos no calibrados se retiraron.
- **Backend:** migraciones Alembic, salud/readiness, autenticación interna de Jev, proxy Next.js con credenciales compartidas, presupuesto local, gzip, `dictConfig`, request ID y consulta acotada del catálogo de ejecuciones.
- **Operaciones:** panel con leases, heartbeat, último éxito, próximo vencimiento visible para workers embebidos, errores y decisiones. `backend.job_runner` permite ejecutar una tarea habilitada manualmente sin saltarse el lease.
- **Documentación:** README sincronizado y doce documentos técnicos en `docs/`, con límites de fuentes y arquitectura.

La inspección externa de solo lectura confirmó que [IDEAM publica series observadas y remite a DHIME para consulta y descarga](https://www.ideam.gov.co/nuestra-entidad/meteorologia/datos/observados). También se inspeccionó en forma ligera el [dataset IDEAM de estaciones en datos.gov.co](https://www.datos.gov.co/d/57sv-p2fu): incluye estación, sensor, fecha, valor, ubicación y unidad, y devolvió registros recientes de Antioquia. El esquema observado no declara zona horaria ni estado de validación por fila, así que quedó catalogado como candidato y no se mezcló con series modelables.

## Estado de las fases

| Fase | Estado al corte |
|---|---|
| 0. Protección, dependencias y secretos | Rama/backup, auditorías y revisión inicial completados; no hubo rotación de credenciales. |
| 1. Frontend | Implementado; checks finales no ejecutados por solicitud del usuario. |
| 2. Ingesta y scheduler | Commits de base de datos cercados por propiedad del lease; pacing por proveedor local al proceso y efectos externos no cercados. |
| 3. Machine learning | Requisitos y gates implementados; no hay datos suficientes/modelos en la base para pronósticos válidos. |
| 4. Jev | Política, herramientas, proxy y trazabilidad implementados; autenticación compartida y límites locales. Prioridad y expiración de políticas no tienen semántica operativa para autorizaciones de ejecución inmediata. |
| 5. Anomalías, clustering y correlaciones | Implementados con límites estadísticos explicitados. |
| 6. Backend | Componentes implementados; rendimiento actual no medido y autenticación de usuario final no individual. |
| 7. Datos, backup y retención | Backup y retención preview-first documentados; no hay backup automático ni restauración aislada ejecutada en este corte. |
| 8. Tests y cobertura | Sin tests añadidos o ejecutados en esta continuación, por instrucción del usuario. No se declara esta fase validada. |
| 9. CI/CD y contenedores | Configuración presente; no se ejecutaron workflow ni Docker build. |
| 10. Documentación | README y documentos técnicos actualizados. |
| 11. Validación integral | No ejecutada: no se hicieron tests, typecheck, lint, build, Docker ni ingestas de verificación. |
| 12. Entrega | Este informe y `IMPLEMENTATION_PROGRESS.md`. |

## Limitaciones y trabajo restante

- Ninguna fuente tiene una ejecución en la base posterior al 30/10/2026. El scheduler debe iniciarse en el entorno operativo con sus variables verificadas.
- No hay `model_runs`, nowcasts persistidos ni pronósticos de estación válidos. La serie disponible no autoriza a reducir requisitos ni a inventar resultados.
- La incertidumbre de los pronósticos no está calibrada. No se publican bandas como intervalos de confianza.
- El timestamp del dataset Socrata IDEAM no aclara zona horaria/calidad; DHIME documenta el canal para series con controles de calidad.
- Los commits en base de datos de jobs del scheduler y de la CLI manual validan y extienden su lease en la misma transacción. El fencing no detiene el hilo ni revierte llamadas externas o efectos de archivos ya iniciados. El pacing tampoco coordina cuotas globales entre procesos; manténgase un solo scheduler con SQLite.
- NASA POWER Daily solicita UTC de forma explícita y guarda el estándar temporal tanto por fila como por ejecución; su [contrato oficial](https://power.larc.nasa.gov/docs/services/api/temporal/daily/) confirma `time-standard=UTC`.
- El acceso de Jev usa credenciales Basic compartidas, sin identidad individual ni MFA; los rate limits locales no coordinan instancias. En exposición de red se requiere proxy HTTPS y limitación de solicitudes en el gateway.
- La rotación de claves, las llamadas remotas, la restauración aislada, la prueba de contenedores y las métricas de rendimiento requieren operación/configuración externa y no se declararon realizadas.
- `frontend/next-env.d.ts` conserva una modificación local preexistente del usuario y quedó fuera de los commits.

## Instrucciones operativas

1. Configura `.env` a partir de `.env.example` y `frontend/.env.local` a partir de `frontend/.env.local.example`. No pongas secretos en variables `NEXT_PUBLIC_*`.
2. Instala dependencias: `uv sync --locked`; en `frontend/`, `npm ci`.
3. Para una base vacía, aplica `uv run alembic upgrade head`. Para una base existente, sigue primero el backup y la comparación de esquema descritos en README; no uses `stamp` como atajo.
4. Inicia FastAPI: `uvicorn backend.main:app --host 127.0.0.1 --port 8000`.
5. Inicia el scheduler independiente con `DEEPCLIMATE_EMBEDDED_WORKERS=false` en el API y `uv run python -m backend.scheduler_main` en otro proceso. Compose usa servicios separados.
6. Inicia el frontend: desde `frontend/`, `npm run dev`.
7. Ejecuta una vez un trabajo habilitado y no ocupado: `uv run python -m backend.job_runner siata_historical`, `... automl` o `... model_forecasts`. La CLI comparte lease y política con el scheduler.
8. Crea/verifica backups con `uv run python -m backend.database.backup create` y `uv run python -m backend.database.backup verify <archivo>`. Restaura solo a un archivo nuevo siguiendo [backup y recuperación](docs/backup-and-recovery.md).

No se incluyen comandos de tests en esta entrega porque el usuario indicó que no se ejecutaran.

## Historial Git

Rama de respaldo: `wip/rediseno-oct` (`3cef039`). Rama de implementación: `feat/deepclimate-production`. Este informe refleja 115 commits desde la base de respaldo. No se reescribió el historial ni se hizo squash.

Los hashes de implementación están agrupados por fase; los dos cambios más recientes aparecen en fase 2 y los documentos de cierre en fase 12. Los tres commits marcados en fase 8 son históricos y preceden a la instrucción actual de no ejecutar tests.

| Fase | Cambios | Hashes |
|---|---|---|
| 0 | Protección del checkout y dependencias | `d32c7e4`, `9f69b2e` |
| 1 | Recuperación y páginas frontend | `b7995da`, `152ee74`, `b348a4e`, `3ecc4a6`, `19c7360`, `1aa9e30`, `d899455`, `e501f8f`, `8a87993`, `881eba0`, `e905749`, `e148f68`, `60efd5a`, `a34d434` |
| 2 | Ingesta, scheduler, leases, fuentes y backfill | `178c1b0`, `12a7fed`, `de96a6e`, `4e71d26`, `c0ec343`, `6f09e83`, `ce2f03f`, `42050e9`, `eb6e30d`, `60bc8f8`, `9fcd8fc`, `935c7a2`, `9d314ec`, `5450f02`, `89e16e9`, `002daa6`, `ae1dc66`, `7f1cccc`, `2448978`, `e11e542`, `8716df1` |
| 3 | ML, elegibilidad, horizonte y validación | `251f299`, `e6085a0`, `556809f`, `e334877`, `c97fba3`, `b4e20f7`, `d10394b`, `56b7d51`, `696e4d8`, `00cab50` |
| 4 | Jev, decisiones, seguridad y trazabilidad | `197131f`, `142f15a`, `1430b03`, `badbbf8`, `6ad6655`, `b87cab5`, `f210684`, `0318d41` |
| 5 | Alertas, anomalías, clustering y correlaciones | `5797bbf`, `7cb4c5f`, `55bd942`, `2359974` |
| 6 | API, datos, seguridad, logging y rendimiento | `13738d5`, `bf84d13`, `746d108`, `d36f5fc`, `88ab816`, `d758aad`, `b86c692`, `cde176b`, `0698b94`, `7a1800e`, `435f673`, `806eb6e`, `66d3c0c`, `952481c`, `b6af5a8` |
| 7 | Backup y retención | `d4a1c18`, `f15ab86` |
| 8 | Tests previos en historial; ninguno en esta continuación | `7dff60c`, `34b387b`, `c024167` |
| 9 | Workflows y contenedores | `ac3645a`, `27a6d25` |
| 10 | README y documentación técnica/operativa | `aec0ea8`, `8e6be1f`, `a65df1e`, `324bd9d`, `1aa2d74`, `1cfce2b`, `ae08189`, `427fef7`, `7a57024`, `5418660`, `c77ef7c`, `f81776c`, `a34ece3`, `8d7684e`, `655e98d`, `bde0e1a`, `b2caedc`, `25658c3`, `6978b45`, `8fad4a0`, `d6c87c7`, `0db59fe`, `7af928a`, `0ef1b65`, `c37fc50`, `7854e26` |
| 12 | Registro de avance | `af6e1c8`, `60107d5`, `896c187`, `c2a4c5e`, `d1368c1` |

