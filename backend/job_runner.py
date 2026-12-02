"""Run one configured pipeline job with the scheduler's shared lease rules."""

import argparse
import asyncio
import json
import logging
import sys

from backend.logging_config import configure_logging
from backend.database.connection import init_db
from backend.services.scheduler import pipeline_jobs, run_once_with_lease

logger = logging.getLogger(__name__)


def main() -> int:
    configure_logging()
    init_db()
    jobs = {source_id: job for source_id, _interval, job in pipeline_jobs()}
    parser = argparse.ArgumentParser(description="Ejecuta una vez un trabajo habilitado de DeepClimate.")
    parser.add_argument("job", choices=sorted(jobs), help="Identificador del trabajo programado")
    args = parser.parse_args()

    try:
        result = asyncio.run(run_once_with_lease(args.job, jobs[args.job]))
    except Exception as exc:
        logger.exception("Manual pipeline job failed source=%s", args.job)
        print(json.dumps({"source_id": args.job, "status": "failed", "error": type(exc).__name__}, ensure_ascii=False))
        return 1

    print(json.dumps(result, ensure_ascii=False, default=str))
    return 1 if result.get("status") in {"failed", "partial", "lease_held"} else 0


if __name__ == "__main__":
    sys.exit(main())
