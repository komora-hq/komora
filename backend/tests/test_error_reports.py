import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest
import sentry_sdk
from conftest import SITE
from pydantic import SecretStr
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from komora.error_reports import report_errors
from komora.main import create_app
from komora.settings import Settings


@pytest.fixture
def reports(settings: Settings) -> Iterator[list[dict[str, Any]]]:
    """What Komora would send to Sentry."""
    sent: list[dict[str, Any]] = []

    class Kept(Transport):
        def capture_envelope(self, envelope: Envelope) -> None:
            if event := envelope.get_event():
                sent.append(dict(event))

    dsn = SecretStr("https://key@sentry.example.org/1")
    report_errors(settings.model_copy(update={"sentry_dsn": dsn}), Kept)
    yield sent
    sentry_sdk.get_global_scope().set_client(None)


async def test_an_error_is_reported_without_anything_about_the_person(
    settings: Settings, reports: list[dict[str, Any]]
) -> None:
    app = create_app(settings, run_worker=False)

    @app.post("/api/broken/{token}")
    async def broken(token: str) -> None:
        raise RuntimeError("it broke")

    http = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app),
        base_url=SITE,
        cookies={"komora_session": "secret-session"},
    )
    with pytest.raises(RuntimeError):
        await http.post(
            "/api/broken/secret-invite?page=secret-page",
            json={"phone": "+380 44 123 4567"},
            headers={"Authorization": "Bearer secret-header"},
        )

    [report] = reports
    assert report["exception"]["values"][-1]["value"] == "it broke"
    assert report["transaction"] == "/api/broken/{token}"
    assert report["request"] == {"method": "POST"}
    assert report["release"].startswith("komora@")
    # The lines of code around each step are sent too, and this test's own have the secrets in them.
    for frame in report["exception"]["values"][-1]["stacktrace"]["frames"]:
        for context in ("pre_context", "context_line", "post_context"):
            frame.pop(context, None)
    sent = json.dumps(report)
    for secret in ("secret-invite", "secret-page", "380 44", "secret-session", "secret-header"):
        assert secret not in sent


async def test_logged_errors_are_reported(reports: list[dict[str, Any]]) -> None:
    logging.getLogger("komora.worker").error("Telegram does not answer")
    assert [report["logentry"]["message"] for report in reports] == ["Telegram does not answer"]


def test_nothing_is_reported_without_a_dsn(settings: Settings) -> None:
    report_errors(settings)
    assert not sentry_sdk.get_client().is_active()
