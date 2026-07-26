"""Parses DigiKey Product Information API v4 JSON into compact, LLM-friendly dicts.

Field names below (ProductVariations, StandardPricing, DigiKeyProductNumber, ...)
follow DigiKey's documented/community-confirmed v4 schema. All access goes through
`.get()` with safe defaults, and is isolated to this one module, so if DigiKey
adjusts field names the fix is contained here rather than scattered across tools.
"""

from typing import Any


def _price_breaks(pricing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "quantity": entry.get("BreakQuantity"),
            "unit_price": entry.get("UnitPrice"),
            "total_price": entry.get("TotalPrice"),
        }
        for entry in pricing or []
    ]


def _best_variation_pricing(variations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for variation in variations or []:
        standard_pricing = variation.get("StandardPricing")
        if standard_pricing:
            return _price_breaks(standard_pricing)
    return []


def summarize_search_result(product: dict[str, Any]) -> dict[str, Any]:
    variations = product.get("ProductVariations") or []
    price_breaks = _best_variation_pricing(variations)
    return {
        "digikey_part_number": product.get("DigiKeyProductNumber"),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "manufacturer": (product.get("Manufacturer") or {}).get("Name"),
        "description": (product.get("Description") or {}).get("ProductDescription"),
        "datasheet_url": product.get("DatasheetUrl"),
        "product_url": product.get("ProductUrl"),
        "unit_price": price_breaks[0]["unit_price"] if price_breaks else None,
        "quantity_available": product.get("QuantityAvailable"),
    }


def summarize_product_details(product: dict[str, Any]) -> dict[str, Any]:
    description = product.get("Description") or {}
    variations = product.get("ProductVariations") or []
    parameters = [
        {"name": p.get("ParameterText"), "value": p.get("ValueText")}
        for p in product.get("Parameters") or []
    ]
    variation_summaries = [
        {
            "package_type": (v.get("PackageType") or {}).get("Name"),
            "quantity_available": v.get("QuantityAvailableforPackageType"),
            "price_breaks": _price_breaks(v.get("StandardPricing") or []),
        }
        for v in variations
    ]
    return {
        "digikey_part_number": product.get("DigiKeyProductNumber"),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "manufacturer": (product.get("Manufacturer") or {}).get("Name"),
        "description": description.get("ProductDescription"),
        "detailed_description": description.get("DetailedDescription"),
        "datasheet_url": product.get("DatasheetUrl"),
        "product_url": product.get("ProductUrl"),
        "category": (product.get("Category") or {}).get("Name"),
        "parameters": parameters,
        "quantity_available": product.get("QuantityAvailable"),
        "price_breaks": _best_variation_pricing(variations),
        "variations": variation_summaries,
    }


def summarize_pricing(payload: dict[str, Any]) -> dict[str, Any]:
    """Parses the lighter `/pricing` endpoint response. Its exact schema is not
    independently verified against a live DigiKey response (no credentials were
    available while building this), so this checks a few plausible locations
    for the same fields `/productdetails` exposes rather than assuming one
    fixed shape. Verify against a real sandbox call and simplify once confirmed.
    """
    product = payload.get("Product") or payload
    variations = product.get("ProductVariations") or payload.get("ProductPricings") or []
    return {
        "digikey_part_number": product.get("DigiKeyProductNumber"),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "quantity_available": product.get("QuantityAvailable"),
        "price_breaks": _best_variation_pricing(variations),
    }
