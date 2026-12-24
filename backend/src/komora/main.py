"""The web server. Run it with: uvicorn komora.main:create_app --factory"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.sessions import SessionMiddleware

from komora.auth.providers import Providers
from komora.auth.routes import router as auth_router
from komora.communities.routes import router as communities_router
from komora.db import Db
from komora.errors import ApiError, api_error_response
from komora.settings import Settings
from komora.web import SafeHeaders, SameSiteOnly, serve_web_app


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title="Komora",
        version=version("komora"),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        generate_unique_id_function=lambda route: route.name,
    )
    app.state.settings = settings
    app.state.db = async_sessionmaker(engine, expire_on_commit=False)
    app.state.providers = Providers(settings.oidc_providers)

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key.get_secret_value(),
        session_cookie="komora_signin",
        max_age=3600,
        path="/api/auth",
        same_site="lax",
        https_only=settings.https,
    )
    app.add_middleware(SameSiteOnly, origin=settings.public_url)
    app.add_middleware(SafeHeaders)
    app.add_exception_handler(ApiError, api_error_response)

    app.include_router(auth_router, prefix="/api")
    app.include_router(communities_router, prefix="/api")

    @app.get("/api/health", include_in_schema=False)
    async def health(db: Db) -> dict[str, str]:
        await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    if settings.web_dir:
        serve_web_app(app, settings.web_dir)
    return app
