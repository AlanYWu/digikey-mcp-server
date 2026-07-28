import httpx
import pytest

from digikey_mcp.client import DigiKeyApiError, DigiKeyClient, DigiKeyNotFoundError
from digikey_mcp.config import DigiKeyConfig

TOKEN_RESPONSE = {"access_token": "tok", "expires_in": 600}


def make_config() -> DigiKeyConfig:
    return DigiKeyConfig(
        client_id="id",
        client_secret="secret",
        env="sandbox",
        locale_site="US",
        locale_language="en",
        locale_currency="USD",
    )


def make_client(handler) -> DigiKeyClient:
    return DigiKeyClient(make_config(), transport=httpx.MockTransport(handler))


async def test_search_keyword_parses_results():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        assert request.url.path == "/products/v4/search/keyword"
        return httpx.Response(
            200,
            json={
                "ProductsCount": 1,
                "Products": [
                    {
                        "ManufacturerProductNumber": "MFR-1",
                        "Manufacturer": {"Name": "Acme"},
                        "Description": {"ProductDescription": "A resistor"},
                        "DatasheetUrl": "http://example.com/ds.pdf",
                        "ProductUrl": "http://example.com/product",
                        "QuantityAvailable": 500,
                        "UnitPrice": 0.25,
                        # Reel first, mirroring live responses: its 2500-piece ladder
                        # must not be mistaken for the single-unit price.
                        "ProductVariations": [
                            {
                                "DigiKeyProductNumber": "DK-1-TR",
                                "PackageType": {"Name": "Tape & Reel (TR)"},
                                "StandardPricing": [
                                    {"BreakQuantity": 2500, "UnitPrice": 0.05, "TotalPrice": 125.0}
                                ],
                            },
                            {
                                "DigiKeyProductNumber": "DK-1-CT",
                                "PackageType": {"Name": "Cut Tape (CT)"},
                                "StandardPricing": [
                                    {"BreakQuantity": 1, "UnitPrice": 0.25, "TotalPrice": 0.25}
                                ],
                            },
                        ],
                    }
                ],
            },
        )

    client = make_client(handler)
    try:
        result = await client.search_keyword("resistor")
    finally:
        await client.aclose()

    assert result["product_count"] == 1
    product = result["products"][0]
    assert product["digikey_part_number"] == "DK-1-TR"
    assert product["manufacturer"] == "Acme"
    assert product["unit_price"] == 0.25
    assert product["quantity_available"] == 500


async def test_get_product_details_parses_variations_and_parameters():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        assert request.url.path == "/products/v4/search/DK-1/productdetails"
        return httpx.Response(
            200,
            json={
                "Product": {
                    "ManufacturerProductNumber": "MFR-1",
                    "Manufacturer": {"Name": "Acme"},
                    "Description": {"ProductDescription": "A resistor", "DetailedDescription": "1k ohm"},
                    "DatasheetUrl": "http://example.com/ds.pdf",
                    "ProductUrl": "http://example.com/product",
                    "Category": {"Name": "Resistors"},
                    "QuantityAvailable": 500,
                    "UnitPrice": 0.1,
                    "Parameters": [{"ParameterText": "Resistance", "ValueText": "1k Ohm"}],
                    "ProductVariations": [
                        {
                            "DigiKeyProductNumber": "DK-1-CT",
                            "PackageType": {"Name": "Cut Tape"},
                            "QuantityAvailableforPackageType": 200,
                            "MinimumOrderQuantity": 1,
                            "StandardPricing": [
                                {"BreakQuantity": 1, "UnitPrice": 0.1, "TotalPrice": 0.1}
                            ],
                        }
                    ],
                }
            },
        )

    client = make_client(handler)
    try:
        result = await client.get_product_details("DK-1")
    finally:
        await client.aclose()

    assert result["digikey_part_number"] == "DK-1-CT"
    assert result["category"] == "Resistors"
    assert result["parameters"] == [{"name": "Resistance", "value": "1k Ohm"}]
    assert result["price_breaks"] == [{"quantity": 1, "unit_price": 0.1, "total_price": 0.1}]
    assert result["variations"][0]["digikey_part_number"] == "DK-1-CT"
    assert result["variations"][0]["package_type"] == "Cut Tape"
    assert result["variations"][0]["quantity_available"] == 200


async def test_get_pricing_parses_product_pricings_envelope():
    """The /pricing response has no `Product` wrapper and nulls its product-level
    QuantityAvailable, so stock has to come from the package-type variations."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        assert request.url.path == "/products/v4/search/DK-1/pricing"
        return httpx.Response(
            200,
            json={
                "ProductsCount": 1,
                "ProductPricings": [
                    {
                        "ManufacturerProductNumber": "MFR-1",
                        "Manufacturer": {"Name": "Acme"},
                        "Description": {"ProductDescription": "A resistor"},
                        "QuantityAvailable": None,
                        "ProductVariations": [
                            {
                                "DigiKeyProductNumber": "DK-1-CT",
                                "QuantityAvailableforPackageType": 200,
                                "PackageType": {"Name": "Cut Tape"},
                                "StandardPricing": [
                                    {"BreakQuantity": 1, "UnitPrice": 0.25, "TotalPrice": 0.25},
                                    {"BreakQuantity": 10, "UnitPrice": 0.17, "TotalPrice": 1.7},
                                ],
                            },
                            {
                                "DigiKeyProductNumber": "DK-1-TR",
                                "QuantityAvailableforPackageType": 5000,
                                "PackageType": {"Name": "Tape & Reel (TR)"},
                                "StandardPricing": [
                                    {"BreakQuantity": 2500, "UnitPrice": 0.05, "TotalPrice": 125.0}
                                ],
                            },
                        ],
                    }
                ],
            },
        )

    client = make_client(handler)
    try:
        result = await client.get_pricing("DK-1")
    finally:
        await client.aclose()

    assert result["digikey_part_number"] == "DK-1-CT"
    assert result["manufacturer_part_number"] == "MFR-1"
    assert result["quantity_available"] == 5000
    assert result["unit_price"] == 0.25
    assert result["price_breaks"][0] == {"quantity": 1, "unit_price": 0.25, "total_price": 0.25}


async def test_get_pricing_handles_empty_match():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        return httpx.Response(200, json={"ProductsCount": 0, "ProductPricings": []})

    client = make_client(handler)
    try:
        result = await client.get_pricing("NOPE")
    finally:
        await client.aclose()

    assert result["digikey_part_number"] is None
    assert result["price_breaks"] == []


async def test_get_product_details_not_found_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        return httpx.Response(404, json={"error": "not found"})

    client = make_client(handler)
    try:
        with pytest.raises(DigiKeyNotFoundError):
            await client.get_product_details("NOPE")
    finally:
        await client.aclose()


async def test_server_error_raises_digikey_api_error():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        return httpx.Response(500, text="boom")

    client = make_client(handler)
    try:
        with pytest.raises(DigiKeyApiError):
            await client.get_product_details("DK-1")
    finally:
        await client.aclose()


async def test_rate_limiter_retries_after_429():
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json=TOKEN_RESPONSE)
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(
            200,
            json={"ProductsCount": 0, "Products": []},
        )

    client = make_client(handler)
    try:
        result = await client.search_keyword("resistor")
    finally:
        await client.aclose()

    assert attempts == 2
    assert result["product_count"] == 0
