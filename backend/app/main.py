"""FastAPI application entry point.

Run from the `backend` folder:
    uvicorn app.main:app --reload --port 8000
Then open http://localhost:8000 (dashboard) or http://localhost:8000/docs (API docs).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import PROJECT_TITLE, __version__
from .api import routes_evaluations, routes_meta
from .config import FRONTEND_DIR, get_settings
from .database import dialect_name, init_db
from .services import ServiceError

log = logging.getLogger("hitl")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = dialect_name()
    if db == "sqlite":
        log.warning("DATABASE_URL is not set - using the SQLite fallback file. Set DATABASE_URL in backend/.env to use PostgreSQL.")
    else:
        log.info("Connected to %s", db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=PROJECT_TITLE,
        version=__version__,
        description="Confidence-aware PROCEED / ESCALATE middleware with human review, across four demo service domains.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ServiceError)
    async def _service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        problems = []
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", []) if p != "body")
            msg = err.get("msg", "Invalid value").removeprefix("Value error, ")
            problems.append(f"{loc}: {msg}" if loc else msg)
        return JSONResponse(status_code=422, content={"detail": "; ".join(problems), "errors": problems})

    app.include_router(routes_meta.router)
    app.include_router(routes_evaluations.router)

    if settings.serve_frontend and FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    return app


app = create_app()
