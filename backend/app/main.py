"""FastAPI application entry point for Twiggy Genie backend."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  Ensure all ORM models are registered on Base.metadata
from app.api.routes import agent, auth, cart, eval as eval_routes, health, orders, restaurants
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db import session as db_session_module
from app.db.base import Base
from app.mcp_server.server import build_mcp_http_app, build_mcp_server
from app.services.exceptions import DomainError
from app.services.order_service import advance_all_active_orders

logger = logging.getLogger(__name__)


async def _order_simulator_loop(interval_seconds: int, min_step_age_seconds: int) -> None:
    """Optional background loop advancing active orders through lifecycle stages."""
    while True:
        await asyncio.sleep(max(1, interval_seconds))
        try:
            with db_session_module.SessionLocal() as db:
                advance_all_active_orders(db, min_step_age_seconds=min_step_age_seconds)
        except Exception:
            logger.exception("Order simulator tick failed")


def create_app() -> FastAPI:
    """Application factory mounting both Commerce API and remote Streamable HTTP MCP (/mcp)."""
    settings = get_settings()
    mcp_server = build_mcp_server()
    mcp_http_app = build_mcp_http_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(settings.LOG_LEVEL)
        Base.metadata.create_all(bind=db_session_module.engine)

        # Auto-seed idempotently only if catalog is empty (helps fresh Render/Postgres deploys)
        try:
            from sqlalchemy import func, select
            from app.models.restaurant import Restaurant
            from scripts.seed_db import seed_database

            with db_session_module.SessionLocal() as db:
                if (db.scalar(select(func.count(Restaurant.id))) or 0) == 0:
                    if settings.dataset_path.is_dir():
                        logger.info("Empty catalog detected; seeding dataset from %s", settings.dataset_path)
                        seed_database(db, settings.dataset_path)
        except Exception:
            logger.exception("Automatic startup seed check failed (continuing startup)")

        simulator_task: asyncio.Task[None] | None = None
        if settings.ENABLE_ORDER_SIMULATOR:
            simulator_task = asyncio.create_task(
                _order_simulator_loop(
                    settings.SIMULATOR_INTERVAL_SECONDS,
                    settings.SIMULATOR_MIN_STEP_AGE_SECONDS,
                )
            )

        async with mcp_server.session_manager.run():
            logger.info(
                "Started %s v%s (env=%s, mcp=/mcp)",
                settings.APP_NAME,
                settings.APP_VERSION,
                settings.ENVIRONMENT,
            )
            try:
                yield
            finally:
                if simulator_task is not None:
                    simulator_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await simulator_task
                logger.info("Shutting down %s", settings.APP_NAME)

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Twiggy Genie Commerce API and remote MCP Server — India AI Open Round 2.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": exc.code, "detail": exc.message, "details": exc.details},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"error": "internal_server_error", "detail": "An unexpected error occurred."},
        )

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(eval_routes.router)
    application.include_router(restaurants.router)
    application.include_router(cart.router)
    application.include_router(orders.router)
    application.include_router(agent.router)

    # Mount last so /health and /api/* match first, while /mcp matches with zero 307 redirect
    application.mount("/", mcp_http_app)
    return application


app = create_app()
