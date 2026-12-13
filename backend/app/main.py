"""Student Retention & Dropout Risk Analytics API."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import admin, auth, models, operations, students
from app.core.config import get_settings
from app.database.migrations import run_migrations
from app.database.mongo import connect, disconnect, get_db
from app.services import risk, users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = await connect()
    await run_migrations(db)
    await users.ensure_bootstrap_admin(db)
    try:
        risk.store()
        await risk.sync_model_versions(db)
        log.info("models loaded: %s", {s: m.version for s, m in risk.store().models.items()})
    except Exception:
        # The API still serves records and analytics; prediction endpoints return 503.
        log.exception("could not load models; run `python -m scripts.train`")
    s = get_settings()
    if s.seed_demo_on_start and s.mongodb_url.startswith("memory://"):
        from scripts.seed_demo import seed
        created = await seed(db, log=log.info)
        for email, role, pw in created:  # ephemeral in-memory accounts, dev only
            log.warning("DEV demo account  %-10s %-24s %s", role, email, pw)
    yield
    await disconnect()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="Student Retention & Dropout Risk Analytics API",
        version="2.0.0",
        description="Risk scores support human-led outreach only and must never be used to penalise students.",
        lifespan=lifespan,
        docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=False,  # bearer tokens, not cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000, request_id)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
                  for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    for r in (auth.router, students.router, operations.router, models.router, admin.router):
        app.include_router(r)

    @app.get("/api/health", tags=["health"])
    async def health():
        try:
            await get_db().command("ping")
            db_ok = True
        except Exception:
            db_ok = False
        try:
            models_loaded = sorted(risk.store().models)
        except Exception:
            models_loaded = []
        return {"status": "ok" if db_ok and models_loaded else "degraded",
                "database": db_ok, "models": models_loaded}

    return app


app = create_app()
