import os
import time
import httpx

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

from logging_config import setup_logging

load_dotenv()

logger = setup_logging()

app = FastAPI(title="FastAPI Datadog Logging Demo")

# ---------------------------------------------------------------------------
# Datadog HTTP Log Intake (direct shipping, no agent required)
# ---------------------------------------------------------------------------

DD_API_KEY = os.getenv("DD_API_KEY", "")
DD_SITE = os.getenv("DD_SITE", "datadoghq.com")  # e.g. datadoghq.eu for EU
DD_LOG_INTAKE = f"https://http-intake.logs.{DD_SITE}/api/v2/logs"
DD_SERVICE = os.getenv("DD_SERVICE", "fastapi-demo")
DD_ENV = os.getenv("DD_ENV", "development")


async def send_to_datadog(level: str, message: str, extra: dict | None = None) -> bool:
    """
    Ship a log entry directly to the Datadog HTTP Logs Intake API.

    Returns True on success, False on failure.
    Requires DD_API_KEY to be set.
    """
    if not DD_API_KEY:
        logger.warning("DD_API_KEY not set — skipping direct Datadog log shipping")
        return False

    payload = {
        "ddsource": "python",
        "ddtags": f"env:{DD_ENV},version:1.0.0",
        "hostname": os.uname().nodename,
        "service": DD_SERVICE,
        "status": level,
        "message": message,
    }
    if extra:
        payload.update(extra)

    headers = {
        "DD-API-KEY": DD_API_KEY,
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.post(DD_LOG_INTAKE, json=payload, headers=headers)
            resp.raise_for_status()
            logger.info("Log shipped to Datadog", extra={"status_code": resp.status_code})
            return True
    except httpx.HTTPError as exc:
        logger.error("Failed to ship log to Datadog", extra={"error": str(exc)})
        return False


# ---------------------------------------------------------------------------
# Middleware — log every request
# ---------------------------------------------------------------------------

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    logger.info(
        "HTTP request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    logger.info("Root endpoint called")
    return {"message": "FastAPI + Datadog logging demo", "status": "ok"}


@app.get("/health")
async def health():
    logger.debug("Health check")
    return {"status": "healthy"}


@app.post("/log")
async def log_message(body: dict):
    """
    Emit a log locally AND ship it directly to Datadog Logs Intake.

    Expected body:
        {
            "level":   "info" | "warning" | "error",   (default: "info")
            "message": "your log message",
            "extra":   {}                               (optional key/value pairs)
        }
    """
    level = body.get("level", "info").lower()
    message = body.get("message", "")
    extra = body.get("extra", {})

    if not message:
        raise HTTPException(status_code=422, detail="'message' field is required")

    # Emit locally via Python logging
    log_fn = getattr(logger, level, logger.info)
    log_fn(message, extra=extra or None)

    # Ship directly to Datadog
    shipped = await send_to_datadog(level, message, extra or None)

    return {
        "logged": True,
        "level": level,
        "message": message,
        "datadog_shipped": shipped,
    }


@app.get("/test-datadog")
async def test_datadog():
    """
    Convenience endpoint: sends a test log entry straight to Datadog.
    Use this to verify your DD_API_KEY and DD_SITE are correct.
    """
    logger.info("Test log to Datadog triggered")
    shipped = await send_to_datadog(
        "info",
        "Hello from FastAPI! Datadog logging is working.",
        {"endpoint": "/test-datadog", "env": DD_ENV},
    )
    return {
        "datadog_shipped": shipped,
        "dd_site": DD_SITE,
        "service": DD_SERVICE,
        "hint": "Check Datadog Logs Explorer for your log entry.",
    }


@app.get("/simulate-error")
async def simulate_error():
    """Emit an error-level log entry (locally + Datadog)."""
    logger.error("Simulated error log", extra={"trigger": "simulate-error endpoint"})
    await send_to_datadog(
        "error",
        "Simulated error from FastAPI",
        {"trigger": "simulate-error endpoint", "env": DD_ENV},
    )
    return {"simulated": "error", "check": "Datadog Logs Explorer"}
