"""Errors the API returns on purpose. The web app translates each code."""

from enum import StrEnum

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorCode(StrEnum):
    SIGNED_OUT = "signed_out"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INVITE_INVALID = "invite_invalid"
    CROSS_SITE = "cross_site"


class Problem(BaseModel):
    code: ErrorCode


class ApiError(Exception):
    def __init__(self, status: int, code: ErrorCode) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


async def api_error_response(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, ApiError)
    return JSONResponse({"code": error.code}, error.status)
