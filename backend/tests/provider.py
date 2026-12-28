"""A small but real OpenID Connect provider: it checks PKCE and signs its tokens."""

import base64
import hashlib
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import parse_qsl
from urllib.parse import urlencode
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi import Request
from fastapi import Response
from joserfc import jwt
from joserfc.jwk import RSAKey
from server import running

CLIENT_ID = "komora"
CLIENT_SECRET = "komora-secret"
OUTSIDE = "http://id.komora.test"
"""Where browsers reach the provider named "docker". The server uses the inside address."""


class FakeProvider:
    """Serves any number of independent providers, one per path: <url>/<name>."""

    def __init__(self) -> None:
        self.url = ""
        self.key = RSAKey.generate_key(2048, {"kid": "test"})
        self._codes: dict[str, tuple[dict[str, str], dict[str, Any]]] = {}

    def approve(self, authorize_url: str, claims: dict[str, Any]) -> str:
        """Do what a person does on the provider's page. Returns where they are sent next."""
        address = urlsplit(authorize_url)
        asked = {name: values[0] for name, values in parse_qs(address.query).items()}
        assert asked["client_id"] == CLIENT_ID
        assert asked["response_type"] == "code"
        assert asked["code_challenge_method"] == "S256"
        assert "openid" in asked["scope"].split()
        code = secrets.token_urlsafe()
        issuer = authorize_url.split("/authorize")[0]
        now = int(time.time())
        defaults = {
            "iss": issuer,
            "aud": CLIENT_ID,
            "nonce": asked["nonce"],
            "iat": now,
            "exp": now + 300,
        }
        self._codes[code] = (asked, defaults | claims)
        return f"{asked['redirect_uri']}?{urlencode({'code': code, 'state': asked['state']})}"

    def logout_token(self, name: str, key: RSAKey | None = None, **claims: Any) -> str:
        """What the provider sends to apps when someone signs out there."""
        now = int(time.time())
        defaults = {
            "iss": f"{self.url}/{name}",
            "aud": CLIENT_ID,
            "iat": now,
            "jti": secrets.token_urlsafe(),
            "events": {"http://schemas.openid.net/event/backchannel-logout": {}},
        }
        header = {"alg": "RS256", "kid": "test"}
        return jwt.encode(
            header, {k: v for k, v in (defaults | claims).items() if v is not None}, key or self.key
        )

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/{name}/.well-known/openid-configuration", response_model=None)
        def discovery(name: str) -> dict[str, Any] | Response:
            if name == "broken":
                return Response("<h1>Back soon</h1>", media_type="text/html")
            inside = f"{self.url}/{name}"
            issuer = f"{OUTSIDE}/{name}" if name == "docker" else inside
            return {
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{inside}/token",
                "jwks_uri": f"{inside}/keys",
                "end_session_endpoint": f"{issuer}/logout",
                "id_token_signing_alg_values_supported": ["RS256"],
            }

        @app.get("/{name}/keys")
        def keys(name: str) -> dict[str, Any]:
            return {"keys": [self.key.as_dict(private=False)]}

        @app.post("/{name}/token")
        async def token(name: str, request: Request) -> dict[str, Any]:
            form = dict(parse_qsl((await request.body()).decode()))
            asked, claims = self._codes.pop(form["code"])
            basic = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
            digest = hashlib.sha256(form["code_verifier"].encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            if (
                request.headers["authorization"] != f"Basic {basic}"
                or form["redirect_uri"] != asked["redirect_uri"]
                or challenge != asked["code_challenge"]
            ):
                raise HTTPException(400)
            return {
                "access_token": "unused",
                "token_type": "Bearer",
                "expires_in": 300,
                "id_token": jwt.encode({"alg": "RS256", "kid": "test"}, claims, self.key),
            }

        return app


@contextmanager
def running_provider() -> Iterator[FakeProvider]:
    provider = FakeProvider()
    with running(provider.app()) as url:
        provider.url = url
        yield provider
