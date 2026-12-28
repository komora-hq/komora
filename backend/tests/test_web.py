from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import SITE
from conftest import Browser
from pydantic import ValidationError

from komora.main import create_app
from komora.settings import Settings


@pytest.fixture
def web(tmp_path: Path, settings: Settings, browser: Browser) -> Browser:
    """A visitor to a server that also serves a built web app."""
    folder = tmp_path / "web"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("the web app")
    (folder / "icon.svg").write_text("<svg/>")
    (folder / "assets" / "index-abc123.js").write_text("code")
    (tmp_path / "private.txt").write_text("private")
    return Browser(create_app(settings.model_copy(update={"web_dir": folder})), browser.provider)


@pytest.mark.parametrize("path", ["/", "/c/building-12", "/join/abc"])
async def test_every_page_address_opens_the_web_app(web: Browser, path: str) -> None:
    page = await web.http.get(path)
    assert page.text == "the web app"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-cache"
    assert (await web.http.head(path)).status_code == 200


async def test_built_files_are_served(web: Browser) -> None:
    assert (await web.http.get("/icon.svg")).headers["content-type"] == "image/svg+xml"
    asset = await web.http.get("/assets/index-abc123.js")
    assert asset.text == "code" and "immutable" in asset.headers["cache-control"]
    assert (await web.http.get("/assets/index-old.js")).status_code == 404


@pytest.mark.parametrize(
    "path", ["/..%2Fprivate.txt", "/%2e%2e/private.txt", "/assets/..%2F..%2Fprivate.txt"]
)
async def test_files_outside_the_web_folder_stay_private(web: Browser, path: str) -> None:
    assert "private" not in (await web.http.get(path)).text


async def test_unknown_api_address_is_an_error_not_a_page(web: Browser) -> None:
    response = await web.http.get("/api/nothing")
    assert response.status_code == 404 and response.json() == {"code": "not_found"}


@pytest.mark.parametrize(
    "headers", [{"origin": "https://elsewhere.example"}, {"sec-fetch-site": "same-site"}]
)
async def test_changes_from_another_site_are_refused(
    browser: Browser, headers: dict[str, str]
) -> None:
    await browser.sign_in("Olena")
    body = {"name": "Not my idea"}
    refused = await browser.http.post("/api/communities", json=body, headers=headers)
    assert refused.status_code == 403 and refused.json() == {"code": "cross_site"}
    own = {"origin": SITE, "sec-fetch-site": "same-origin"}
    assert (await browser.http.post("/api/communities", json=body, headers=own)).status_code == 201


async def test_addresses_are_not_passed_on_to_other_sites(
    new_browser: Callable[[], Browser],
) -> None:
    response = await new_browser().http.get("/api/health")
    assert response.json() == {"status": "ok"}
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_two_providers_cannot_share_an_id(settings: Settings) -> None:
    provider = settings.oidc_providers[0]
    with pytest.raises(ValidationError, match="needs its own id"):
        Settings.model_validate(settings.model_dump() | {"oidc_providers": [provider, provider]})
