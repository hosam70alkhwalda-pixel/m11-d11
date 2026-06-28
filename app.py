"""Toy FastAPI service for the Module 11 Core Skills Drill.

Two endpoints (POST /echo, GET /sum) on an in-memory app:
  1. Three Prometheus metrics declared at module scope (requests_total,
     request_latency_seconds, inflight_requests).
  2. Three ASGI middlewares (RequestId, StructuredLogging, Metrics) wired
     onto the app in the correct order.
  3. /metrics mounted via prometheus_client.make_asgi_app().
"""

import contextvars
import json
import logging
import time
import uuid

from fastapi import FastAPI
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app
from starlette.middleware.base import BaseHTTPMiddleware

# ---------------------------------------------------------------------------
# Metrics (module scope)
# ---------------------------------------------------------------------------

requests_total = Counter(
    "requests_total",
    "Total HTTP requests",
    ["path", "status"],
)

request_latency_seconds = Histogram(
    "request_latency_seconds",
    "Request latency in seconds",
    ["path"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10],
)

inflight_requests = Gauge(
    "inflight_requests",
    "In-flight requests",
)

# ---------------------------------------------------------------------------
# Request-id context var
# ---------------------------------------------------------------------------

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)

logger = logging.getLogger("app")


# ---------------------------------------------------------------------------
# Middlewares
# ---------------------------------------------------------------------------


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        req_id = uuid.uuid4().hex
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000

        log_entry = {
            "ts": time.time(),
            "level": "INFO",
            "request_id": request_id_var.get(),
            "path": request.url.path,
            "status": response.status_code,
            "latency_ms": elapsed_ms,
        }
        logger.info(json.dumps(log_entry))
        return response


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        is_metrics = request.url.path.startswith("/metrics")

        if not is_metrics:
            inflight_requests.inc()

        start = time.perf_counter()

        try:
            response = await call_next(request)

            elapsed = time.perf_counter() - start

            requests_total.labels(
                path=request.url.path,
                status=str(response.status_code),
            ).inc()

            request_latency_seconds.labels(
                path=request.url.path
            ).observe(elapsed)

            return response

        finally:
            if not is_metrics:
                inflight_requests.dec()

class EchoRequest(BaseModel):
    message: str


app = FastAPI(title="M11 Drill — Toy FastAPI Service")

# Added innermost-first: Metrics (innermost) -> StructuredLogging -> RequestId (outermost)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(StructuredLoggingMiddleware)
app.add_middleware(MetricsMiddleware)

app.mount("/metrics", make_asgi_app())


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.post("/echo")
def echo(req: EchoRequest):
    return {"echo": req.message}


@app.get("/sum")
def sum_endpoint(a: int = 0, b: int = 0):
    return {"sum": a + b}