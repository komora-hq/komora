"""Prints the API description that the web app's types are generated from."""

import json

from komora.main import create_app
from komora.settings import Settings


def main() -> None:
    settings = Settings.model_validate(
        {
            "database_url": "postgresql+psycopg://unused",
            "public_url": "http://localhost",
            "secret_key": "x" * 32,
            "oidc_providers": [
                {
                    "id": "example",
                    "name": "Example",
                    "issuer": "http://localhost",
                    "client_id": "example",
                    "client_secret": "example",
                }
            ],
        }
    )
    print(json.dumps(create_app(settings).openapi(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
