import httpx
import pytest

from digikey_mcp.auth import DigiKeyAuth, DigiKeyAuthError
from digikey_mcp.config import DigiKeyConfig


def make_config(client_id="id", client_secret="secret") -> DigiKeyConfig:
    return DigiKeyConfig(
        client_id=client_id,
        client_secret=client_secret,
        env="sandbox",
        locale_site="US",
        locale_language="en",
        locale_currency="USD",
    )


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_get_token_fetches_and_caches():
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(200, json={"access_token": "tok-1", "expires_in": 600})

    auth = DigiKeyAuth(make_config())
    async with make_client(handler) as client:
        token1 = await auth.get_token(client)
        token2 = await auth.get_token(client)

    assert token1 == "tok-1"
    assert token2 == "tok-1"
    assert call_count == 1


async def test_get_token_refreshes_after_expiry():
    tokens = iter(["tok-1", "tok-2"])
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(200, json={"access_token": next(tokens), "expires_in": 0})

    auth = DigiKeyAuth(make_config())
    async with make_client(handler) as client:
        token1 = await auth.get_token(client)
        token2 = await auth.get_token(client)

    assert token1 == "tok-1"
    assert token2 == "tok-2"
    assert call_count == 2


async def test_missing_credentials_raises_without_network_call():
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={"access_token": "x", "expires_in": 600})

    auth = DigiKeyAuth(make_config(client_id="", client_secret=""))
    async with make_client(handler) as client:
        with pytest.raises(DigiKeyAuthError):
            await auth.get_token(client)

    assert called is False


async def test_non_200_token_response_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_client"})

    auth = DigiKeyAuth(make_config())
    async with make_client(handler) as client:
        with pytest.raises(DigiKeyAuthError):
            await auth.get_token(client)
