"""The identity providers people can sign in with."""

from collections.abc import Iterable
from collections.abc import Iterator

from authlib.integrations.starlette_client import OAuth
from authlib.integrations.starlette_client import StarletteOAuth2App

from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.settings import OIDCProvider


class Providers:
    def __init__(self, providers: Iterable[OIDCProvider]) -> None:
        self._settings = {provider.id: provider for provider in providers}
        self._oauth = OAuth()
        for provider in self._settings.values():
            usual_place = f"{provider.issuer.rstrip('/')}/.well-known/openid-configuration"
            self._oauth.register(
                name=provider.id,
                issuer=provider.issuer,
                server_metadata_url=provider.discovery_url or usual_place,
                client_id=provider.client_id,
                client_secret=provider.client_secret.get_secret_value(),
                client_kwargs={"scope": provider.scope, "code_challenge_method": "S256"},
            )

    def __iter__(self) -> Iterator[OIDCProvider]:
        return iter(self._settings.values())

    def get(self, provider_id: str) -> tuple[OIDCProvider, StarletteOAuth2App]:
        provider = self._settings.get(provider_id)
        client = self._oauth.create_client(provider_id) if provider else None
        if provider is None or client is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return provider, client
