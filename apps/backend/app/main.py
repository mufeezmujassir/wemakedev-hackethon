
"""PromiseGate API. Alembic owns schema creation."""
import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    agent_runs,
    auth,
    commercial,
    health,
    internal,
    promise_gates,
    repairs,
    requirements,
    tenants,
    test_cases,
    tickets,
    users,
)
from app.core.config import get_settings
from app.core.exceptions import install_handlers

settings = get_settings()
logging.basicConfig(level=settings.log_level, format='{"level":"%(levelname)s","message":"%(message)s"}')
app = FastAPI(title=settings.app_name, version="0.1.0")

configured_frontend = settings.frontend_url.strip()
allowed_origins = [
    "http://localhost:5173" if configured_frontend == "*" else configured_frontend,
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Internal-Token", "X-Correlation-ID", "X-Worker-ID", "X-Lease-Token"],
)


@app.middleware("http")
async def correlation(request: Request, call_next):
    supplied = request.headers.get("X-Correlation-ID", "")
    request.state.correlation_id = supplied if supplied and len(supplied) <= 100 and supplied.isascii() else str(uuid4())
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = request.state.correlation_id
    return response


install_handlers(app)
app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.add_api_route("/api/health", health.health, methods=["GET"], tags=["health"])
for router in (auth.router, tenants.router, users.router, tickets.router, requirements.router, test_cases.router, internal.router, commercial.router):
    app.include_router(router, prefix="/api/v1")
for router in (agent_runs.internal, agent_runs.review, agent_runs.ticket_review, promise_gates.internal, promise_gates.review, repairs.internal, repairs.internal_repair, repairs.review):
    app.include_router(router, prefix="/api/v1")


@app.get("/")
def root():
    return {"application": settings.app_name}


