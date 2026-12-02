"""Central logging configuration for the API and the standalone scheduler.

The platform emits one JSON object per line when ``DEEPCLIMATE_LOG_FORMAT=json``
(recommended for containers) and a compact human-readable line otherwise.
Loggers never receive credentials: connectors only log source ids and error
classes, never request headers or payload secrets.
"""

import datetime
import json
import logging
import logging.config
import os

from backend.api.request_context import request_id_context


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_context.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_context.get(),
            "service": os.getenv("DEEPCLIMATE_SERVICE_NAME", "deepclimate"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    level_name = os.getenv("DEEPCLIMATE_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    use_json = os.getenv("DEEPCLIMATE_LOG_FORMAT", "text").lower() == "json"
    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "request_context": {"()": "backend.logging_config.RequestContextFilter"},
        },
        "formatters": {
            "json": {"()": "backend.logging_config.JsonFormatter"},
            "text": {
                "format": "%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "filters": ["request_context"],
                "formatter": "json" if use_json else "text",
                "level": level,
            },
        },
        "loggers": {
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
        },
        "root": {"level": level, "handlers": ["console"]},
    })
