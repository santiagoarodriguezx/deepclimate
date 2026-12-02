# Deployment

## Local development

Python dependencies are locked in `uv.lock`; frontend dependencies are locked in `frontend/package-lock.json`. Copy `.env.example` to `.env` and `frontend/.env.local.example` to `frontend/.env.local`, then start FastAPI and Next.js using the commands in the root README. In development, the API lifespan may host the workers.

## Docker Compose

Compose defines four services:

1. `migrate` runs `alembic upgrade head` against the persistent database volume and exits.
2. `api` serves FastAPI on loopback port 8000 with embedded workers disabled.
3. `scheduler` runs `python -m backend.scheduler_main` against the same database volume.
4. `frontend` serves Next.js on loopback port 3000 and forwards server-side API requests to the API service.

Start with `docker compose up --build -d`; inspect with `docker compose ps` and `docker compose logs -f api scheduler`. Stop with `docker compose down`; the named data volume remains. The compose configuration includes health checks and restarts but does not provide backups, TLS termination, or multi-host orchestration.

Ports bind to `127.0.0.1`. For remote access, terminate HTTPS at a trusted reverse proxy, apply authentication/rate controls there, and do not expose the internal API directly. Supply secrets through the deployment environment; do not bake them into images. `DEEPCLIMATE_AUTO_CREATE_SCHEMA=false` is set in the container services so the migration service owns schema changes.

Container deployment has not been verified in this continuation because Docker is unavailable in the working environment. See [operations](operations.md) and [backup/recovery](backup-and-recovery.md) before operating persistent data.
