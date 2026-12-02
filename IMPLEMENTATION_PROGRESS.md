# IMPLEMENTATION_PROGRESS

Living log of the DeepClimate stabilization and production-readiness effort.
Committed incrementally; each phase records decisions, verification and pending work.

## Branching model

- Backup of the pre-existing redesign: `wip/rediseno-oct` (commit `3cef039`).
- Implementation branch: `feat/deepclimate-production`.
- SQLite backup taken before structural work: `data/backups/siata_intelligence.pre-implementation.db` (gitignored).
- No history rewriting, no force push, no destructive resets.

## Ground rules

- Preserve the existing redesigned UI and working backend modules.
- No fabricated observations, metrics or predictions.
- No lowering of statistical requirements to force training.
- No `any`, `@ts-ignore`, ESLint disables or silent `except` swallowing.
- No secrets committed; `.env` stays out of Git.
- Every logical change gets its own Conventional Commit.

## Estado actual — 2026-12-02

### Fase 0 — Protección y estabilización
- [x] Inspección de ramas, historial, cambios pendientes y arquitectura.
- [x] Rama de respaldo `wip/rediseno-oct` y rama `feat/deepclimate-production`.
- [x] Backup SQLite consistente antes de migraciones estructurales.
- [x] Auditoría de dependencias: `npm audit` sin vulnerabilidades reportadas; `uv lock --check` sin cambios; `pip-audit` sin vulnerabilidades conocidas en dependencias fijadas.
- [x] Revisión inicial de secretos: `.env` y `frontend/.env.local` ignorados/no rastreados; búsqueda por patrones comunes no encontró claves en el checkout ni historial inspeccionado. No se leyeron ni rotaron credenciales; el escaneo por patrones no es prueba exhaustiva.

### Fase 1 — Frontend
- [x] Recuperación satelital, pureza/hidratación, rutas meteorológicas/aire/pronóstico/anomalías/modelos, tema y limpieza de código muerto.
- [x] Tablas de datos y trazabilidad de Jev con estructura semántica y desplazamiento accesible.
- [ ] No se repitieron typecheck, lint, build ni pruebas en esta continuación, por instrucción explícita del usuario.

### Fase 2 — Ingesta y scheduler
- [x] Scheduler independiente, leases renovables, recuperación de expiración, backfill con checkpoints, procedencia/calidad y catálogo consultable.
- [x] Reintentos exponenciales con jitter, pacing local por host, `Retry-After`, estado de última ejecución correcta, errores y heartbeat.
- [x] CLI manual allowlisted para backfill/AutoML/pronósticos, con el mismo lease renovable del scheduler.
- [x] Commits de jobs scheduler/manual protegidos por fence condicional del lease dentro de la transacción.
- [ ] El pacing/cuota por proveedor sigue siendo local al proceso; mantener un scheduler con SQLite.
- [ ] IDEAM Socrata se registra como candidato, no se ingiere: el esquema publicado no declara zona horaria ni estado de validación por observación.

### Fase 3 — ML
- [x] Diagnósticos de elegibilidad, requisitos por horizonte, validación temporal, baselines y auditoría de promoción/rechazo.
- [ ] La base local no tiene modelos registrados. No hay pronósticos de estación válidos hasta reunir series continuas y recientes; la incertidumbre no está calibrada.

### Fase 4 — Jev
- [x] Herramientas tipadas y allowlist, presupuestos, proxy autenticado, decisiones persistentes `allow/defer/skip/retry/quarantine`, asociación a ejecuciones y trazabilidad con latencia.
- [x] Errores de herramientas se sanitizan antes de incluirse en contexto enviado a explicadores remotos.
- [ ] Autenticación Basic compartida y límites locales por proceso no proporcionan identidad individual/MFA ni rate limiting coordinado. Prioridad/expiración de políticas no tienen semántica operativa porque cada autorización corresponde a una ejecución inmediata.

### Fase 5 — Anomalías, clustering y correlaciones
- [x] Detector temporal y eventos, deduplicación, clustering estandarizado con diagnósticos, correlaciones horarias alineadas y limitaciones estadísticas expuestas.

### Fase 6 — Backend
- [x] Lifespan y workers separados/embebidos configurables, Alembic con migración aplicada al SQLite local, autenticación interna del agente, límites de solicitud, compresión, salud/readiness, `dictConfig`, request ID y lockfile Python.
- [ ] No se midieron de nuevo latencia/tamaño/cantidad de consultas del dashboard; gzip está habilitado, su impacto no está medido.

### Fase 7 — Persistencia
- [x] SQLite WAL/timeout, backups consistentes, restauración documentada, retención preview-first y desactivada por defecto.
- [ ] No hay backup automático ni restauración ejecutada sobre copia aislada en esta continuación.

### Fase 8 — Pruebas y calidad
- [ ] Sin pruebas nuevas o ejecutadas en esta continuación por solicitud del usuario. Los resultados históricos anotados abajo pertenecen a turnos anteriores.

### Fase 9 — CI/CD y despliegue
- [x] Workflows, Dockerfiles, Compose, usuarios no privilegiados donde aplica y comandos DX presentes en el repositorio.
- [x] Los workflows automáticos de calidad del PR #1 pasaron; no ejecutaron suites de tests. No se ejecutó Docker build.

### Fase 10 — Documentación
- [x] README y los 12 documentos técnicos requeridos actualizados; diagramas Mermaid y limitaciones externas descritas.

### Fase 11 — Validación integral
- [ ] No se ejecutaron suites de tests ni Docker build. Los workflows automáticos de GitHub hicieron typecheck, lint, build y auditorías al procesar el PR #1.
- [x] Se activaron ingestas operativas reales por solicitud del usuario; sus resultados y límites se registran abajo. No son resultados de pruebas.

### Fase 12 — Entrega
- [x] `IMPLEMENTATION_REPORT.md` registra métricas locales, auditorías, historial agrupado, límites y comandos operativos.

### Línea base previa a reactivar el scheduler
- Estaciones: 465; observaciones: 7.284; modelos: 0; fuentes con historial hasta el 30/10/2026.

### Estado local tras reactivar el scheduler — SQLite consultado en solo lectura
- Estaciones: 465; observaciones: 50.428; `model_runs`: 0; `forecast_runs`: 303 (300 `horizon_not_validated`, 3 `station_not_found`).
- Pronósticos de corto horizonte: 161; productos regionales: 957; eventos ambientales: 4; ejecuciones de fuentes: 18.
- SIATA en vivo terminó `success` a las 22:26:23 UTC; el endpoint de frescura encontró 23 de 101 estaciones PM2.5 con dato válido en los últimos 30 minutos. La última lectura válida era de las 22:14 UTC.
- Open-Meteo y NASA POWER terminaron `success` a las 22:24 UTC. El backfill continúa desde checkpoints, pero su estado sigue siendo `partial`.
- Antes del ajuste `dd5c989`, el endpoint de salud respondió `healthy` pese a la cobertura parcial; ahora `api_status` distingue la disponibilidad del API de `status=degraded` en la frescura PM2. No se alteró ni borró el historial existente.

### Commits de esta continuación
- Scheduler/políticas: `935c7a2`, `6ad6655`, `9d314ec`, `25658c3`, `6978b45`, `002daa6`, `d6c87c7`, `ae1dc66`, `7af928a`, `89e16e9`.
- Jev: `b87cab5`, `f210684`, `0318d41`, `0ef1b65`.
- Operaciones y fuentes: `5450f02`, `8fad4a0`, `b6af5a8`, `7f1cccc`, `0db59fe`.
- Ejecución manual y entrega: `2448978`, `c37fc50`, `7854e26`, `5d68f45`.
- No se agregó, ejecutó ni cambió de nombre ningún test.
- `frontend/next-env.d.ts` fue regenerado por Next.js al iniciar la vista; `frontend/AGENTS.md` y `data/source_catalog.json` recibieron cambios locales generados por Next.js/descubrimiento y no se incluyeron en commits.
- El historial del PR #1 se conserva en `main`; los commits del arreglo operativo siguen separados en `fix/scheduler-due-calculation`.

## Decisions log

- 2026-12-02: Preserve the entire October redesign verbatim on `wip/rediseno-oct`
  before any change, so every subsequent commit is reviewable in isolation.
- 2026-12-02: Keep SQLite for now; the observed volume (7k observations, one writer)
  does not justify a database migration, but new code must avoid locking the schema to SQLite.

## Known limitations carried into implementation

- Local `model_runs` is empty: no station reaches the screening minimum with the
  current data volume. This is a data-continuity problem, not an algorithm tweak.
- Rainfall observations mostly carry `retrieval_timestamp` only; they must not be
  used for temporal precipitation models.

## Continuation — 2026-12-02

- `42050e9`: claim expired scheduler leases using a conditional update and reject
  renewal after expiry. Concurrent SQLite lease claims and ownership are tested.
- `eb6e30d`: reject historical archives that cannot be completely processed;
  failed ingestion records no longer count as completed checkpoints.
- Historical archives exceeding the configured XLS limit remain unavailable until
  per-sheet resumable checkpoints are implemented. Previously completed archives
  may have been only partially processed and require a non-destructive audit.
- A Python thread cannot be stopped by cancelling its asyncio task: a job may
  continue after lease loss. Cooperative cancellation or fencing is still needed
  before claiming exclusive execution under failures.
- Verification: all 42 backend tests and `python -m compileall -q backend tests`
  passed after both changes. No external providers queried.

## Further continuation — 2026-12-02

- `60bc8f8`: detect heartbeat renewal errors and wait for a running thread after
  lease loss before retrying locally. Cross-process fencing remains necessary.
- `197131f`, `142f15a`: report unavailable freshness honestly, measure complete
  Jev response latency, and resolve municipal station IDs from the catalog.
  Selection is deterministic, not yet ranked by observation coverage.
- `251f299`, `c024167`: do not describe heuristic forecast bands as calibrated
  95% intervals in Jev; stabilize the latency regression test.
- The forecasting API and chart still expose heuristic bands. They require an
  explicit end-to-end uncertainty contract or calibrated validation before use.
- `POST /api/agent/query` remains unauthenticated: do not expose it publicly
  until user authentication, internal authorization and abuse controls are in place.
- Verification: 48 backend tests passed; `python -m compileall -q backend tests`
  passed. Frontend and external integrations were not checked in this continuation.

## Continuation without tests — 2026-12-02

- `bf84d13`: require an internal credential for agent queries, with a local
  per-process request budget and fail-closed behavior when unconfigured.
- `746d108`, `d36f5fc`, `d758aad`: add a same-origin Next.js agent proxy with
  separate shared user authentication, request size limit, timeout and sign-in.
- `aec0ea8`, `8e6be1f`: document environment configuration and deployment limits.
- `88ab816`: enable gzip for larger API responses; impact has not been measured.
- This is shared Basic authentication, not individual accounts or MFA. HTTPS and
  proxy-level rate limiting are required outside loopback; in-process limits do
  not coordinate instances. The new access flow has not been validated.
- At the time of this entry, lease fencing, calibrated uncertainty, migrations
  and deployment readiness remained open; later continuation entries record
  the migration and database-commit fencing work.

## Continuation — 2026-12-02

- `9fcd8fc`: SIATA historical backfill resumes from persisted per-sheet
  checkpoints, caps sheets per invocation, records incomplete parse errors, and
  only marks an archive completed after every XLS sheet was processed.
- The parser version advances to `2.0.0`; prior completed archives are replayed
  and deduplicated using the observation uniqueness key, avoiding trusting older
  archive-level completion records that did not prove full processing.
- No tests were added or run, per user instruction.

## Continuación — cierre de temporalidad y fencing — 2026-12-02

- `e11e542`: NASA POWER Daily solicita `time-standard=UTC` de forma explícita y conserva el estándar en metadatos de ejecución y filas. El endpoint oficial confirma este parámetro; las fechas diarias guardadas representan medianoche UTC del día válido.
- `8716df1`: los commits de cada sesión abierta dentro de jobs programados o manuales validan y extienden condicionalmente el lease antes del commit. La actualización del lease queda en la misma transacción que los resultados, así un worker cuya propiedad venció no confirma escrituras de base de datos tras el takeover.
- El fencing no puede detener hilos bloqueados ni cubrir efectos fuera de la base (por ejemplo, una descarga ya iniciada); tampoco coordina cuotas externas entre procesos. No se ejecutaron pruebas ni validaciones de código, por instrucción del usuario.

## Continuación — actualización operativa SIATA — 2026-12-02

- `f98326a`: el cálculo del vencimiento consultaba instancias ORM después de cerrar su sesión; ahora proyecta columnas escalares y el worker deja errores de agenda visibles y reintenta en vez de terminarse.
- `e6ab289`: los sidecars de metadatos del backfill se ignoran junto con los archivos crudos.
- `2f6d06b`: documenta el comportamiento de recuperación del scheduler.
- `dd5c989`: `/api/health` informa disponibilidad del API por separado y agrega cobertura, denominador y distribución; cobertura PM2.5 parcial ya no aparece como estado general `healthy`.
- Se iniciaron FastAPI y el scheduler independiente contra la base local compartida. La actualización manual y el siguiente ciclo SIATA terminaron correctamente; SIATA contabilizó 546 registros en el ciclo periódico, 23 estaciones PM2.5 tenían hora válida reciente, Open-Meteo insertó 385 productos y NASA POWER 70.
- La API responde en local y el scheduler sigue activo; se desactivaron los workers embebidos de FastAPI para evitar duplicar el scheduler. No se ejecutaron suites de tests.

## Continuación — backfill y vigencia local — 2026-12-02

- `bd1df1e`: el importador histórico relaciona observaciones por ID/código de estación; si el código no tiene una coincidencia única, cuenta las filas omitidas en el checkpoint en vez de abortar la hoja. El archivo XLS no contiene coordenadas de `MED-MANT`, así que no se inventó una estación ni ubicación.
- La corrida real del backfill avanzó cuatro hojas y procesó el XLS bloqueante; registró 5.161 filas omitidas de `MED-MANT`, 72.127 observaciones acumuladas del archivo Mayo–Diciembre 2016 y dejó el archivo `partial` porque quedan hojas pendientes.
- Snapshot local de solo lectura: 465 estaciones, 81.594 observaciones, cero modelos, 303 pronósticos históricos (300 `horizon_not_validated`, 3 `station_not_found`), 161 nowcasts, 957 productos regionales, 5 eventos y 28 ejecuciones de fuentes.
- SIATA en vivo tuvo éxito a las 22:41:52 UTC con 546 registros; PM2.5 más reciente a las 22:28 UTC en 23/101 estaciones (22,8%). `/api/health` indica `api_status=healthy` y `status=degraded`; `/api/dashboard` devolvió HTTP 200 y 972.294 bytes. No son mediciones de benchmark.
- FastAPI y el scheduler standalone siguen activos en localhost. No se ejecutaron tests.
