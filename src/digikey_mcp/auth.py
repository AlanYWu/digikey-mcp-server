import asyncio
import time

import httpx

from .config import DigiKeyConfig

_EXPIRY_SAFETY_BUFFER_SECONDS = 60


class DigiKeyAuthError(RuntimeError):
    pass


class DigiKeyAuth:
    """Fetches and caches an OAuth2 client_credentials access token.

    DigiKey's documented token lifetime is inconsistent across sources, so the
    live `expires_in` from each response is always trusted over any hardcoded
    duration.
    """

    def __init__(self, config: DigiKeyConfig):
        self._config = config
        self._access_token: str | None = None
        self._expires_at: float = 0.0
        self._lock = asyncio.Lock()

    async def get_token(self, client: httpx.AsyncClient) -> str:
        if not self._config.is_configured:
            raise DigiKeyAuthError(
                "DIGIKEY_CLIENT_ID / DIGIKEY_CLIENT_SECRET are not set. "
                "See README.md for how to register a DigiKey developer app."
            )

        async with self._lock:
            if self._access_token is not None and time.monotonic() < self._expires_at:
                return self._access_token

            response = await client.post(
                f"{self._config.base_url}/v1/oauth2/token",
                data={
                    "client_id": self._config.client_id,
                    "client_secret": self._config.client_secret,
                    "grant_type": "client_credentials",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if response.status_code != 200:
                raise DigiKeyAuthError(
                    f"Token request failed ({response.status_code}): {response.text}"
                )

            payload = response.json()
            token = payload.get("access_token")
            expires_in = payload.get("expires_in")
            if not token or not isinstance(expires_in, (int, float)):
                raise DigiKeyAuthError(f"Unexpected token response shape: {payload}")

            self._access_token = token
            self._expires_at = time.monotonic() + expires_in - _EXPIRY_SAFETY_BUFFER_SECONDS
            return token
