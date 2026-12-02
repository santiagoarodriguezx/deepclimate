# DeepClimate — informe de implementación

Fecha de corte: 2026-12-02. Rama base: `main`, actualizada mediante el PR #1. Base histórica de comparación: `wip/rediseno-oct` (`3cef039`). Esta continuación registra la recuperación del scheduler y backfill en `f98326a` y `bd1df1e`, más resultados de operación local.

## Resumen ejecutivo

Se recuperó el frontend, se completaron páginas de producto y documentación, y se endurecieron la ingesta y el scheduler. Esta continuación corrigió un error que terminaba los workers al calcular la próxima ejecución y un código histórico sin correspondencia que bloqueaba el backfill; el scheduler standalone actualizó SIATA con datos reales. Los cambios están en commits separados y el PR #1 quedó fusionado en `main`.

La API local y el scheduler están ejecutándose. Las lecturas SIATA actuales llegan por el API y las fuentes Open-Meteo y NASA POWER registraron ejecuciones correctas. La cobertura sigue parcial y no hay modelos entrenados; no se rebajaron requisitos científicos ni se generaron datos artificiales. No se ejecutó ninguna suite de tests.

## Resultados medidos

La base `data/siata_intelligence.db` se consultó en modo SQLite de solo lectura durante la operación. Los valores observados fueron:

| Métrica | Resultado |
|---|---:|
| Estaciones | 465 |
| Observaciones | 81.594 |
| Modelos (`model_runs`) | 0 |
| Pronósticos históricos (`forecast_runs`) | 303 |
| Pronósticos históricos `horizon_not_validated` | 300 |
| Pronósticos históricos `station_not_found` | 3 |
| Nowcasts de corto horizonte persistidos | 161 |
| Productos regionales | 957 |
| Eventos ambientales | 5 |
| Ejecuciones de fuentes registradas | 28 |
| Última sincronización SIATA | 2026-12-02 22:41:52 UTC · `success` · 546 registros contabilizados |
| Backfill histórico | 72.127 observaciones del archivo 2016-05; `partial`, con 5.161 filas `MED-MANT` omitidas y registradas |
| Últimas ejecuciones regionales | Open-Meteo `success` (385), NASA POWER `success` (70) a las 22:24 UTC |

La consulta de frescura PM2.5 registró 23 estaciones con observaciones válidas en los últimos 30 minutos, de 101 estaciones catalogadas (22,8%); 22 quedaron offline y 56 sin estado verificable. La observación PM2.5 más reciente era de las 22:28 UTC. `/api/health` muestra `api_status=healthy` y `status=degraded` para esa cobertura parcial. El backfill avanza en lotes de cuatro hojas; `MED-MANT` no existe en el catálogo y el XLS no proporciona ubicación, por lo que esas filas se cuentan y se omiten sin bloquear las demás hojas. La respuesta actual de `/api/dashboard` fue HTTP 200 y 972.294 bytes en una consulta, no un benchmark. El scheduler standalone permanece activo y programa SIATA cada 5 minutos.

Auditorías previamente ejecutadas en esta implementación: `npm audit` reportó cero vulnerabilidades; `uv lock --check` no pidió cambios; `pip-audit` no encontró vulnerabilidades conocidas en las dependencias Python fijadas. La búsqueda de patrones comunes de claves no encontró coincidencias en el checkout ni el historial inspeccionado. No se leyeron ni rotaron secretos; una búsqueda por patrones no es una revisión exhaustiva de todas las credenciales posibles.

No se midieron latencia repetida, cantidad de consultas, throughput de inserción, cobertura de tests, consumo de memoria ni resultados Docker/CI. El tamaño indicado para `/api/dashboard` corresponde a una sola respuesta operativa.

## Cambios implementados

- **Frontend:** vista satelital con capas y fechas reales, rutas meteorológica, calidad del aire, predicciones, anomalías y modelos, tema unificado, información de elegibilidad y metadatos de validación.
- **Ingesta:** scheduler independiente con leases persistentes y renovables; backfill por hojas con checkpoints; resolución por ID/código y conteo de filas sin estación; idempotencia; estado de fuentes y procedencia. Se añadieron jitter para reintentos, pacing local por host, respeto a `Retry-After` y ejecución manual bajo el mismo lease.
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
| 6. Backend | Componentes implementados; `/api/health` separa disponibilidad y frescura parcial. Rendimiento actual no medido y autenticación de usuario final no individual. |
| 7. Datos, backup y retención | Backup y retención preview-first documentados; no hay backup automático ni restauración aislada ejecutada en este corte. |
| 8. Tests y cobertura | Sin tests añadidos o ejecutados en esta continuación, por instrucción del usuario. No se declara esta fase validada. |
| 9. CI/CD y contenedores | Los workflows automáticos de calidad del PR #1 pasaron; no se ejecutó Docker build. No contenían suites de tests. |
| 10. Documentación | README y documentos técnicos actualizados. |
| 11. Validación integral | No se ejecutaron suites de tests ni Docker build. Los workflows automáticos del PR #1 pasaron typecheck, lint, build y auditorías; hubo ingestas operativas reales a solicitud del usuario. |
| 12. Entrega | Este informe y `IMPLEMENTATION_PROGRESS.md`. |

## Limitaciones y trabajo restante

- En el entorno local actual el scheduler está activo. Su disponibilidad después de reiniciar el equipo depende de volver a iniciar API y scheduler según la guía operativa.
- Solo 23 de 101 estaciones catalogadas para PM2.5 publicaron observaciones válidas dentro de 30 minutos; la cobertura aún es parcial y otras estaciones aparecen offline o desconocidas.
- El backfill histórico registra ejecuciones parciales y debe continuar desde sus checkpoints; esos datos históricos no sustituyen mediciones actuales.
- No hay `model_runs`, nowcasts persistidos ni pronósticos de estación válidos. La serie disponible no autoriza a reducir requisitos ni a inventar resultados.
- La incertidumbre de los pronósticos no está calibrada. No se publican bandas como intervalos de confianza.
- El timestamp del dataset Socrata IDEAM no aclara zona horaria/calidad; DHIME documenta el canal para series con controles de calidad.
- Los commits en base de datos de jobs del scheduler y de la CLI manual validan y extienden su lease en la misma transacción. El fencing no detiene el hilo ni revierte llamadas externas o efectos de archivos ya iniciados. El pacing tampoco coordina cuotas globales entre procesos; manténgase un solo scheduler con SQLite.
- NASA POWER Daily solicita UTC de forma explícita y guarda el estándar temporal tanto por fila como por ejecución; su [contrato oficial](https://power.larc.nasa.gov/docs/services/api/temporal/daily/) confirma `time-standard=UTC`.
- El acceso de Jev usa credenciales Basic compartidas, sin identidad individual ni MFA; los rate limits locales no coordinan instancias. En exposición de red se requiere proxy HTTPS y limitación de solicitudes en el gateway.
- La rotación de claves, las llamadas remotas, la restauración aislada, la prueba de contenedores y las métricas de rendimiento requieren operación/configuración externa y no se declararon realizadas.
- Next.js regeneró `frontend/next-env.d.ts` al iniciar la vista y dejó el archivo coincidente con Git. También generó un bloque local en `frontend/AGENTS.md`; ese archivo y el catálogo actualizado por descubrimiento permanecen sin commit.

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

La integración principal se hizo mediante PR #1 y merge commit en `main`. Las correcciones operativas están separadas en `fix/scheduler-due-calculation` y se tramitan mediante [PR #2](https://github.com/santiagoarodriguezx/deepclimate/pull/2), sin squash ni reescritura de historial. La rama de respaldo `wip/rediseno-oct` (`3cef039`) permanece intacta.

Los hashes de implementación están agrupados por fase; los follow-ups del scheduler y de salud aparecen en sus fases, y los documentos de cierre en fase 12. Los tres commits marcados en fase 8 son históricos y preceden a la instrucción actual de no ejecutar tests.

| Fase | Cambios | Hashes |
|---|---|---|
| 0 | Protección del checkout y dependencias | `d32c7e4`, `9f69b2e` |
| 1 | Recuperación y páginas frontend | `b7995da`, `152ee74`, `b348a4e`, `3ecc4a6`, `19c7360`, `1aa9e30`, `d899455`, `e501f8f`, `8a87993`, `881eba0`, `e905749`, `e148f68`, `60efd5a`, `a34d434` |
| 2 | Ingesta, scheduler, leases, fuentes y backfill | `178c1b0`, `12a7fed`, `de96a6e`, `4e71d26`, `c0ec343`, `6f09e83`, `ce2f03f`, `42050e9`, `eb6e30d`, `60bc8f8`, `9fcd8fc`, `935c7a2`, `9d314ec`, `5450f02`, `89e16e9`, `002daa6`, `ae1dc66`, `7f1cccc`, `2448978`, `e11e542`, `8716df1`, `f98326a` |
| 3 | ML, elegibilidad, horizonte y validación | `251f299`, `e6085a0`, `556809f`, `e334877`, `c97fba3`, `b4e20f7`, `d10394b`, `56b7d51`, `696e4d8`, `00cab50` |
| 4 | Jev, decisiones, seguridad y trazabilidad | `197131f`, `142f15a`, `1430b03`, `badbbf8`, `6ad6655`, `b87cab5`, `f210684`, `0318d41` |
| 5 | Alertas, anomalías, clustering y correlaciones | `5797bbf`, `7cb4c5f`, `55bd942`, `2359974` |
| 6 | API, datos, seguridad, logging y rendimiento | `13738d5`, `bf84d13`, `746d108`, `d36f5fc`, `88ab816`, `d758aad`, `b86c692`, `cde176b`, `0698b94`, `7a1800e`, `435f673`, `806eb6e`, `66d3c0c`, `952481c`, `b6af5a8`, `dd5c989` |
| 7 | Backup y retención | `d4a1c18`, `f15ab86` |
| 8 | Tests previos en historial; ninguno en esta continuación | `7dff60c`, `34b387b`, `c024167` |
| 9 | Workflows y contenedores | `ac3645a`, `27a6d25` |
| 10 | README y documentación técnica/operativa | `aec0ea8`, `8e6be1f`, `a65df1e`, `324bd9d`, `1aa2d74`, `1cfce2b`, `ae08189`, `427fef7`, `7a57024`, `5418660`, `c77ef7c`, `f81776c`, `a34ece3`, `8d7684e`, `655e98d`, `bde0e1a`, `b2caedc`, `25658c3`, `6978b45`, `8fad4a0`, `d6c87c7`, `0db59fe`, `7af928a`, `0ef1b65`, `c37fc50`, `7854e26`, `e6ab289`, `2f6d06b` |
| 12 | Registro de avance | `af6e1c8`, `60107d5`, `896c187`, `c2a4c5e`, `d1368c1` |

