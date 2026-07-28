import asyncio
from typing import Any

from mcp.server.fastmcp import FastMCP

from .auth import DigiKeyAuthError
from .client import DigiKeyApiError, DigiKeyClient, DigiKeyNotFoundError
from .config import DigiKeyConfig
from .ratelimit import DAILY_QUOTA_LIMIT

mcp = FastMCP("digikey")

_client: DigiKeyClient | None = None


def _get_client() -> DigiKeyClient:
    global _client
    if _client is None:
        _client = DigiKeyClient(DigiKeyConfig.from_env())
    return _client


@mcp.tool()
async def search_products(
    query: str,
    limit: int = 10,
    manufacturer_id: int | None = None,
    category_id: int | None = None,
) -> dict[str, Any]:
    """Search DigiKey's catalog by keyword or part number.

    Args:
        query: Keyword, part number, or description to search for.
        limit: Max number of results to return (default 10).
        manufacturer_id: Optional DigiKey manufacturer ID to filter by.
        category_id: Optional DigiKey category ID to filter by.
    """
    client = _get_client()
    try:
        return await client.search_keyword(query, limit, manufacturer_id, category_id)
    except (DigiKeyAuthError, DigiKeyApiError) as exc:
        return {"error": str(exc)}


@mcp.tool()
async def get_product_details(part_number: str) -> dict[str, Any]:
    """Get full specs, datasheet, pricing, and stock for one DigiKey or
    manufacturer part number.

    Args:
        part_number: A DigiKey part number or manufacturer part number.
    """
    client = _get_client()
    try:
        return await client.get_product_details(part_number)
    except DigiKeyNotFoundError as exc:
        return {"error": str(exc), "found": False}
    except (DigiKeyAuthError, DigiKeyApiError) as exc:
        return {"error": str(exc)}


@mcp.tool()
async def get_bom_pricing_and_stock(
    part_numbers: list[str],
    pricing_only: bool = True,
) -> dict[str, Any]:
    """Check pricing and stock for a list of part numbers (BOM lookup).

    DigiKey's API has no native batch endpoint, so this makes one request per
    part number. Defaults to the lighter pricing-only endpoint to conserve
    DigiKey's daily request quota (1,000/day); pass pricing_only=False for
    full specs per part at the cost of a heavier call per line.

    Args:
        part_numbers: List of DigiKey or manufacturer part numbers to check.
        pricing_only: If True (default), fetch pricing/stock only. If False,
            fetch full product details per part.
    """
    client = _get_client()

    async def lookup(part_number: str) -> dict[str, Any]:
        try:
            if pricing_only:
                data = await client.get_pricing(part_number)
            else:
                data = await client.get_product_details(part_number)
            return {"input_part_number": part_number, "found": True, **data}
        except DigiKeyNotFoundError:
            return {"input_part_number": part_number, "found": False, "error": "not found"}
        except (DigiKeyAuthError, DigiKeyApiError) as exc:
            return {"input_part_number": part_number, "found": False, "error": str(exc)}

    results = await asyncio.gather(*(lookup(p) for p in part_numbers))

    return {
        "results": results,
        "requests_used": client.rate_limiter.total_requests,
        "daily_quota_limit": DAILY_QUOTA_LIMIT,
        "daily_quota_warning": client.rate_limiter.quota_warning(),
    }


def _product_access_hint(exc: DigiKeyApiError, env: str) -> str | None:
    if exc.status_code != 403:
        return None
    if env == "sandbox":
        return (
            "Sandbox does not serve product endpoints to client_credentials (2-legged "
            "OAuth) tokens. This is a known DigiKey defect with no fix ETA, not a "
            "problem with your app. Set DIGIKEY_ENV=production and use a Production "
            "app's credentials. See docs/GETTING_CREDENTIALS.md."
        )
    return (
        "The token is valid but this app is not entitled to Product Information V4. "
        "Add that API product to the app in the DigiKey developer portal."
    )


@mcp.tool()
async def check_auth_status() -> dict[str, Any]:
    """Check whether DigiKey API credentials are configured and actually usable.

    Makes one real product API call, which counts against the daily quota. This is
    deliberate: a successful token fetch does not prove the product endpoints are
    reachable, since DigiKey can issue a valid token and then reject every product
    request with a 403.
    """
    config = DigiKeyConfig.from_env()
    if not config.is_configured:
        return {
            "configured": False,
            "message": "DIGIKEY_CLIENT_ID / DIGIKEY_CLIENT_SECRET are not set. "
            "See README.md for how to register a DigiKey developer app.",
        }

    status: dict[str, Any] = {"configured": True, "env": config.env}
    client = _get_client()

    try:
        await client.verify_auth()
        status["token_fetch"] = "ok"
    except DigiKeyAuthError as exc:
        return {**status, "token_fetch": "failed", "product_access": "not_checked", "error": str(exc)}

    try:
        await client.verify_product_access()
        status["product_access"] = "ok"
    except DigiKeyApiError as exc:
        status["product_access"] = "failed"
        status["error"] = str(exc)
        hint = _product_access_hint(exc, config.env)
        if hint:
            status["hint"] = hint
    except DigiKeyAuthError as exc:
        status["product_access"] = "failed"
        status["error"] = str(exc)

    return status


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
