"""Serving the web app, and the protections every response gets."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi import Response
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp
from starlette.types import Message
from starlette.types import Receive
from starlette.types import Scope
from starlette.types import Send

from komora.errors import ApiError
from komora.errors import ErrorCode

_PAGE_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}
_READ_ONLY = {"GET", "HEAD", "OPTIONS"}


class SameSiteOnly:
    """Refuse changes that another website tries to make through a signed-in person's browser."""

    def __init__(self, app: ASGIApp, origin: str) -> None:
        self.app = app
        self.origin = origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in _READ_ONLY:
            headers = Headers(scope=scope)
            from_elsewhere = headers.get("origin", self.origin) != self.origin
            if from_elsewhere or headers.get("sec-fetch-site") in ("cross-site", "same-site"):
                await JSONResponse({"code": ErrorCode.CROSS_SITE}, 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SafeHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                # Invite links are secrets, so never pass our addresses on to other sites.
                headers["Referrer-Policy"] = "same-origin"
            await send(message)

        await self.app(scope, receive, send_with_headers)


class _Assets(StaticFiles):
    """Built files have a hash in their name, so browsers can keep them for good."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def serve_web_app(app: FastAPI, folder: Path) -> None:
    folder = folder.resolve()
    app.mount("/assets", _Assets(directory=folder / "assets"))

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def web_app(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise ApiError(404, ErrorCode.NOT_FOUND)
        file = (folder / path).resolve()
        if path and file.is_relative_to(folder) and file.is_file():
            return FileResponse(file)
        # Every other address is a page of the web app, which decides what to show.
        return FileResponse(folder / "index.html", headers=_PAGE_HEADERS)
