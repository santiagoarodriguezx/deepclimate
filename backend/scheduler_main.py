"""Standalone autonomous scheduler process.

Runs the same DB-backed workers as the API but without serving HTTP, so the
scheduler can be scaled, restarted and observed independently:

    python -m backend.scheduler_main

Set ``DEEPCLIMATE_EMBEDDED_WORKERS=false`` on the API process when this
entrypoint is used, to avoid two worker sets sharing the same leases.
"""

import asyncio
import logging

from backend.database.connection import init_db
from backend.logging_config import configure_logging
from backend.services.scheduler import periodic_worker, pipeline_jobs

logger = logging.getLogger(__name__)


async def run_workers() -> None:
    init_db()
    jobs = pipeline_jobs()
    if not jobs:
        logger.warning("No pipeline jobs are enabled; check the *_ENABLED environment variables.")
    workers = [
        asyncio.create_task(periodic_worker(source_id, interval, job), name=f"pipeline:{source_id}")
        for source_id, interval, job in jobs
    ]
    logger.info("Standalone scheduler started: %s", [source_id for source_id, _, _ in jobs])
    try:
        await asyncio.Event().wait()
    finally:
        for worker in workers:
            worker.cancel()
        if workers:
            await asyncio.gather(*workers, return_exceptions=True)
        logger.info("Standalone scheduler stopped")


def main() -> None:
    configure_logging()
    try:
        asyncio.run(run_workers())
    except KeyboardInterrupt:
        logger.info("Scheduler interrupted by user")


if __name__ == "__main__":
    main()
