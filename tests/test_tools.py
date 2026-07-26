import pytest

from digikey_mcp import server
from digikey_mcp.client import DigiKeyNotFoundError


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
