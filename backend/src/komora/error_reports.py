"""Tells Sentry, or any service that takes its reports, about errors, if KOMORA_SENTRY_DSN is set.

Reports leave out everything about people: who was signed in, cookies, headers, what they sent, the
address they opened, and the values in the code. Invite links are secrets, and they are addresses.
"""

import logging
from importlib.metadata import version
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.transport import Transport

from komora.settings import Settings

_OFF: Any = {"mode": "off"}


def report_errors(settings: Settings, transport: type[Transport] | None = None) -> None:
    """Start reporting. Errors that Komora logs are reported too, such as from the worker."""
    if not settings.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        release=f"komora@{version('komora')}",
        environment=settings.sentry_environment,
        transport=transport,
        # Errors that are logged, such as from the worker, become reports. Nothing else that is
        # logged is sent, because it can be about people.
        integrations=[
            LoggingIntegration(level=None, event_level=logging.ERROR, breadcrumb_level=None)
        ],
        data_collection={
            "user_info": False,
            "cookies": _OFF,
            "http_headers": {"request": _OFF},
            "http_bodies": [],
            "url_query_params": _OFF,
            "gen_ai": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        before_send=_without_address,
    )


def _without_address(event: Any, _: Any) -> Any:
    """The report's name still says which route, such as /api/join/{token}, but not the token."""
    request = event.get("request")
    if request:
        event["request"] = {"method": request.get("method")}
    return event
