import pytest

from digikey_mcp import server
from digikey_mcp.auth import DigiKeyAuthError
from digikey_mcp.client import DigiKeyApiError, DigiKeyNotFoundError


class FakeRateLimiter:
    total_requests = 3

    def quota_warning(self):
        return None


class FakeClient:
    rate_limiter = FakeRateLimiter()

    async def search_keyword(self, keyword, limit, manufacturer_id, category_id):
        return {"product_count": 1, "products": [{"digikey_part_number": "DK-1"}]}

    async def get_product_details(self, part_number):
        if part_number == "MISSING":
            raise DigiKeyNotFoundError("not found")
        return {"digikey_part_number": part_number, "description": "A part"}

    async def get_pricing(self, part_number):
        if part_number == "MISSING":
            raise DigiKeyNotFoundError("not found")
        return {"digikey_part_number": part_number, "quantity_available": 42}

    async def verify_auth(self):
        return None

    async def verify_product_access(self):
        return None


@pytest.fixture
def fake_client(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(server, "_get_client", lambda: client)
    return client


async def test_search_products_tool(fake_client):
    result = await server.search_products("resistor")
    assert result["product_count"] == 1


async def test_get_product_details_tool_found(fake_client):
    result = await server.get_product_details("DK-1")
    assert result["digikey_part_number"] == "DK-1"


async def test_get_product_details_tool_not_found(fake_client):
    result = await server.get_product_details("MISSING")
    assert result["found"] is False


async def test_bom_lookup_mixes_found_and_missing(fake_client):
    result = await server.get_bom_pricing_and_stock(["DK-1", "MISSING"])
    by_part = {r["input_part_number"]: r for r in result["results"]}
    assert by_part["DK-1"]["found"] is True
    assert by_part["DK-1"]["quantity_available"] == 42
    assert by_part["MISSING"]["found"] is False
    assert result["requests_used"] == 3


async def test_check_auth_status_not_configured(monkeypatch):
    monkeypatch.delenv("DIGIKEY_CLIENT_ID", raising=False)
    monkeypatch.delenv("DIGIKEY_CLIENT_SECRET", raising=False)
    result = await server.check_auth_status()
    assert result["configured"] is False


async def test_check_auth_status_configured(fake_client, monkeypatch):
    monkeypatch.setenv("DIGIKEY_CLIENT_ID", "id")
    monkeypatch.setenv("DIGIKEY_CLIENT_SECRET", "secret")
    result = await server.check_auth_status()
    assert result["configured"] is True
    assert result["token_fetch"] == "ok"
    assert result["product_access"] == "ok"


async def test_check_auth_status_reports_403_despite_valid_token(fake_client, monkeypatch):
    """The failure mode this tool exists to catch: token fetch succeeds while every
    product call is rejected."""

    async def forbidden():
        raise DigiKeyApiError("DigiKey API error 403 for /products/v4/search/keyword", 403)

    monkeypatch.setattr(fake_client, "verify_product_access", forbidden)
    monkeypatch.setenv("DIGIKEY_CLIENT_ID", "id")
    monkeypatch.setenv("DIGIKEY_CLIENT_SECRET", "secret")
    monkeypatch.setenv("DIGIKEY_ENV", "sandbox")

    result = await server.check_auth_status()
    assert result["token_fetch"] == "ok"
    assert result["product_access"] == "failed"
    assert "known DigiKey defect" in result["hint"]


async def test_check_auth_status_403_on_production_blames_entitlement(fake_client, monkeypatch):
    async def forbidden():
        raise DigiKeyApiError("DigiKey API error 403 for /products/v4/search/keyword", 403)

    monkeypatch.setattr(fake_client, "verify_product_access", forbidden)
    monkeypatch.setenv("DIGIKEY_CLIENT_ID", "id")
    monkeypatch.setenv("DIGIKEY_CLIENT_SECRET", "secret")
    monkeypatch.setenv("DIGIKEY_ENV", "production")

    result = await server.check_auth_status()
    assert result["product_access"] == "failed"
    assert "not entitled to Product Information V4" in result["hint"]


async def test_check_auth_status_skips_product_check_when_token_fails(fake_client, monkeypatch):
    async def bad_token():
        raise DigiKeyAuthError("Token request failed (401)")

    monkeypatch.setattr(fake_client, "verify_auth", bad_token)
    monkeypatch.setenv("DIGIKEY_CLIENT_ID", "id")
    monkeypatch.setenv("DIGIKEY_CLIENT_SECRET", "secret")

    result = await server.check_auth_status()
    assert result["token_fetch"] == "failed"
    assert result["product_access"] == "not_checked"
