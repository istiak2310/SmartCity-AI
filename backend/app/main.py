import logging
from collections import Counter
from threading import Lock
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import ai, assistant, auth, complaints, insights, notifications, workflow
from app.models import User

app = FastAPI(title="Smart City AI")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(complaints.router, prefix="/api/v1")
app.include_router(workflow.router, prefix="/api/v1")
app.include_router(notifications.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(insights.router, prefix="/api/v1")
app.include_router(assistant.router, prefix="/api/v1")

request_counts = Counter()
request_seconds = Counter()
metrics_lock = Lock()
logger = logging.getLogger("smartcity.api")


@app.middleware("http")
async def observe_requests(request: Request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unknown")
        elapsed = perf_counter() - start
        with metrics_lock:
            request_counts[(request.method, route, status)] += 1
            request_seconds[(request.method, route, status)] += elapsed
        logger.info("method=%s route=%s status=%d duration_ms=%.1f", request.method, route, status, elapsed * 1000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def readiness(session: auth.DatabaseSession) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ready"}


@app.get("/metrics", response_class=Response)
def metrics(user: Annotated[User, Depends(auth.current_user)]):
    if user.role != "admin":
        raise HTTPException(403, "Administrator account required")
    lines = ["# TYPE smartcity_http_requests_total counter", "# TYPE smartcity_http_request_seconds_total counter"]
    with metrics_lock:
        for (method, route, status), count in request_counts.items():
            labels = f'method="{method}",route="{route}",status="{status}"'
            lines.append(f"smartcity_http_requests_total{{{labels}}} {count}")
            lines.append(f"smartcity_http_request_seconds_total{{{labels}}} {request_seconds[(method, route, status)]}")
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
