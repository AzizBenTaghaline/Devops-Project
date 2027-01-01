"""Metrics, structured logs and tracing for the API."""

import json
import logging
import os
import time

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter("http_requests_total", "Requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Response time", ["method", "path"])
logger = logging.getLogger("task-api")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def setup_observability(app: FastAPI) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)

    @app.middleware("http")
    async def observe(request: Request, call_next) -> Response:
        start = time.perf_counter()
        error = None
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 - logged below, returned as a 500
            error = exc
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        duration = time.perf_counter() - start
        # Label by route template, so /tasks/1 and /tasks/2 share one series.
        path = getattr(request.scope.get("route"), "path", "unmatched")
        status = response.status_code
        REQUESTS.labels(request.method, path, status).inc()
        LATENCY.labels(request.method, path).observe(duration)

        context = trace.get_current_span().get_span_context()
        trace_id = format(context.trace_id, "032x") if context.is_valid else None
        level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        fields = {
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "duration_ms": round(duration * 1000, 2),
            "trace_id": trace_id,
        }
        logger.log(level, "request", extra={"fields": fields}, exc_info=error)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if trace_id:
            response.headers["X-Trace-Id"] = trace_id
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    provider = TracerProvider(resource=Resource.create({"service.name": "task-api"}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls="healthz,metrics")
