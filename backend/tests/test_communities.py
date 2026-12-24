import asyncio
from collections.abc import Callable

import pytest
from conftest import SITE, Browser
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.communities.slugs import slugify

type NewBrowser = Callable[[], Browser]


@pytest.fixture
async def olena(new_browser: NewBrowser) -> Browser:
    """Signed in, and the owner of a community at /communities/building-12."""
    browser = new_browser()
    await browser.sign_in("Olena")
    created = await browser.http.post("/api/communities", json={"name": "  Building 12 "})
    assert created.status_code == 201
    return browser


@pytest.fixture
async def taras(new_browser: NewBrowser) -> Browser:
    """Signed in, and not in any community."""
    browser = new_browser()
    await browser.sign_in("Taras")
    return browser


async def invite_token(owner: Browser, days: int | None = 7) -> str:
    response = await owner.http.post(
        "/api/communities/building-12/invites", json={"expires_in_days": days}
    )
    assert response.status_code == 201
    url: str = response.json()["url"]
    assert url.startswith(f"{SITE}/join/")
    return url.rsplit("/", 1)[1]


async def test_creator_owns_the_community(olena: Browser) -> None:
    expected = {"slug": "building-12", "name": "Building 12", "role": "owner", "member_count": 1}
    assert (await olena.http.get("/api/communities")).json() == [expected]
    assert (await olena.http.get("/api/communities/building-12")).json() == expected


async def test_communities_with_the_same_name_get_different_addresses(taras: Browser) -> None:
    created = await asyncio.gather(
        *(taras.http.post("/api/communities", json={"name": "Building"}) for _ in range(5))
    )
    slugs = {response.json()["slug"] for response in created}
    assert len(slugs) == 5 and "building" in slugs


@pytest.mark.parametrize("name", ["", "   ", "x" * 81])
async def test_community_needs_a_reasonable_name(taras: Browser, name: str) -> None:
    assert (await taras.http.post("/api/communities", json={"name": name})).status_code == 422


@pytest.mark.parametrize("path", ["", "/members", "/invites"])
async def test_outsiders_cannot_tell_that_a_community_exists(
    olena: Browser, taras: Browser, path: str
) -> None:
    real = await taras.http.get(f"/api/communities/building-12{path}")
    made_up = await taras.http.get(f"/api/communities/nothing-here{path}")
    assert real.status_code == made_up.status_code == 404
    assert real.json() == made_up.json() == {"code": "not_found"}


async def test_invite_says_what_it_is_for_before_signing_in(
    olena: Browser, browser: Browser
) -> None:
    preview = await browser.http.get(f"/api/invites/{await invite_token(olena)}")
    assert preview.json() == {
        "community_name": "Building 12",
        "member_count": 1,
        "already_member_of": None,
    }


async def test_joining_with_an_invite(olena: Browser, taras: Browser) -> None:
    token = await invite_token(olena)
    joined = await taras.http.post(f"/api/invites/{token}/accept")
    assert joined.json() == {
        "slug": "building-12",
        "name": "Building 12",
        "role": "member",
        "member_count": 2,
    }
    members = (await taras.http.get("/api/communities/building-12/members")).json()
    assert [(m["name"], m["role"]) for m in members] == [("Olena", "owner"), ("Taras", "member")]
    assert "email" not in members[0]
    preview = await taras.http.get(f"/api/invites/{token}")
    assert preview.json()["already_member_of"] == "building-12"


async def test_opening_an_invite_twice_changes_nothing(olena: Browser, taras: Browser) -> None:
    token = await invite_token(olena, days=None)
    for person in (taras, taras, olena):
        assert (await person.http.post(f"/api/invites/{token}/accept")).status_code == 200
    invites = (await olena.http.get("/api/communities/building-12/invites")).json()
    assert [invite["joined_count"] for invite in invites] == [1]
    community = (await olena.http.get("/api/communities/building-12")).json()
    assert community["role"] == "owner" and community["member_count"] == 2


async def test_members_cannot_manage_invites(olena: Browser, taras: Browser) -> None:
    await taras.http.post(f"/api/invites/{await invite_token(olena)}/accept")
    path = "/api/communities/building-12/invites"
    invite = (await olena.http.get(path)).json()[0]
    for response in (
        await taras.http.get(path),
        await taras.http.post(path, json={}),
        await taras.http.delete(f"{path}/{invite['id']}"),
    ):
        assert response.status_code == 403
        assert response.json() == {"code": "forbidden"}


async def test_invites_stop_working_when_turned_off_or_expired(
    olena: Browser, taras: Browser, db: AsyncSession
) -> None:
    path = "/api/communities/building-12/invites"
    turned_off = await invite_token(olena)
    invite = (await olena.http.get(path)).json()[0]
    assert (await olena.http.delete(f"{path}/{invite['id']}")).status_code == 204
    expired = await invite_token(olena)
    await db.execute(
        text("UPDATE invites SET expires_at = now() WHERE token = :token"), {"token": expired}
    )
    await db.commit()

    for token in (turned_off, expired, "made-up"):
        for response in (
            await taras.http.get(f"/api/invites/{token}"),
            await taras.http.post(f"/api/invites/{token}/accept"),
        ):
            assert response.status_code == 404
            assert response.json() == {"code": "invite_invalid"}
    assert (await olena.http.get(path)).json() == []


async def test_owner_cannot_turn_off_another_communitys_invite(
    olena: Browser, taras: Browser
) -> None:
    token = await invite_token(olena)
    invite = (await olena.http.get("/api/communities/building-12/invites")).json()[0]
    await taras.http.post("/api/communities", json={"name": "Office"})
    await taras.http.delete(f"/api/communities/office/invites/{invite['id']}")
    assert (await taras.http.get(f"/api/invites/{token}")).status_code == 200


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Building 12", "building-12"),
        ("Під'їзд №3, вул. Згурівська", "pidizd-no3-vul-zghurivska"),
        ("Їжаки Євгена та Юлії", "yizhaky-yevhena-ta-yulii"),
        ("Café Zoë", "cafe-zoe"),
        ("🏠", "community"),
        ("a" * 39 + " b", "a" * 39),
    ],
)
def test_addresses_are_readable(name: str, slug: str) -> None:
    assert slugify(name) == slug
