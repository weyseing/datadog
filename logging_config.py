import logging
import os
import sys
from pythonjsonlogger import jsonlogger


def setup_logging() -> logging.Logger:
    """
    Configure structured JSON logging compatible with Datadog.

    Logs are emitted to stdout in JSON format so they can be forwarded
    to Datadog via the Datadog Agent or direct HTTP intake.
    """
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    logger = logging.getLogger("app")
    logger.setLevel(log_level)

    if logger.handlers:
        logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)

    # JSON formatter with Datadog-friendly fields
    formatter = jsonlogger.JsonFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        rename_fields={"asctime": "timestamp", "levelname": "level"},
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    # Prevent propagation to avoid duplicate logs
    logger.propagate = False

    return logger
