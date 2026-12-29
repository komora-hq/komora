"""The web server. Run it with: uvicorn komora.main:create_app --factory"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextlib import suppress
from importlib.metadata import version

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.middleware.sessions import SessionMiddleware

from komora.admin.providers import router as providers_router
from komora.admin.routes import router as admin_router
from komora.auth.backchannel import router as backchannel_router
from komora.auth.routes import router as auth_router
from komora.communities.leaderboard import router as leaderboard_router
from komora.communities.members import router as members_router
from komora.communities.routes import router as communities_router
from komora.db import Db
from komora.error_reports import report_errors
from komora.errors import ApiError
from komora.errors import api_error_response
from komora.items.photos import router as photos_router
from komora.items.routes import router as items_router
from komora.items.storage import storage
from komora.items.suggestions import router as suggestions_router
from komora.live import Live
from komora.loans.routes import router as loans_router
from komora.notifications.routes import router as notifications_router
from komora.requests.routes import router as requests_router
from komora.settings import Settings
from komora.web import SafeHeaders
from komora.web import SameSiteOnly
from komora.web import serve_web_app
from komora.worker import Worker


def create_app(settings: Settings | None = None, *, run_worker: bool = True) -> FastAPI:
    settings = settings or Settings()
    # Before the app exists, so that Sentry can watch its requests.
    report_errors(settings)
    # Connections are kept, because each new one spends 0.2 s and 66 MB on reading the dictionary.
    engine = create_async_engine(
        settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=0
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    live = Live(settings)
    photos = storage(settings)
    worker = Worker(sessions, live, photos)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await asyncio.to_thread(photos.prepare)
        async with sessions() as db:
            await live.load(db)
        work = asyncio.create_task(worker.run()) if run_worker else None
        yield
        if work:
            work.cancel()
            with suppress(asyncio.CancelledError):
                await work
        await live.close()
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
    app.state.live = live
    app.state.db = sessions
    app.state.photos = photos
    app.state.worker = worker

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
    app.include_router(backchannel_router, prefix="/api")
    for router in (
        communities_router,
        members_router,
        leaderboard_router,
        items_router,
        photos_router,
        suggestions_router,
        loans_router,
        requests_router,
        notifications_router,
        admin_router,
        providers_router,
    ):
        app.include_router(router, prefix="/api")

    # For Docker, and for a monitor such as Better Stack or UptimeRobot.
    @app.get("/api/health", include_in_schema=False, response_model=None)
    async def health(db: Db) -> dict[str, str] | JSONResponse:
        await db.execute(text("SELECT 1"))
        if trouble := worker.trouble():
            return JSONResponse({"status": trouble}, 503)
        return {"status": "ok"}

    if settings.web_dir:
        serve_web_app(app, settings.web_dir)
    return app
