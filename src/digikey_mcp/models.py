"""Parses DigiKey Product Information API v4 JSON into compact, LLM-friendly dicts.

Field names below were verified against live production responses (`/search/keyword`,
`/productdetails`, and `/pricing`) rather than taken from the published schema, which
differs in two ways that matter:

- `DigiKeyProductNumber` is a *per-variation* field, not a product-level one. A single
  product has one manufacturer part number but a distinct DigiKey part number for each
  package type (Cut Tape, Tape & Reel, Digi-Reel).
- `/pricing` responses are wrapped in a `ProductPricings` list and have no `Product` key.

All access goes through `.get()` with safe defaults and is isolated to this one module,
so if DigiKey adjusts field names the fix is contained here rather than scattered
across tools.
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


def _variation_part_number(variations: list[dict[str, Any]]) -> str | None:
    """The orderable DigiKey part number, which only exists per package type."""
    for variation in variations or []:
        part_number = variation.get("DigiKeyProductNumber")
        if part_number:
            return part_number
    return None


def _best_variation_pricing(variations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Picks the pricing ladder that starts at the smallest break quantity.

    Each package type carries its own ladder and their order is not meaningful. Reel
    variations frequently start at a 2500-piece minimum, so taking the first one with
    pricing would report a bulk rate as the unit price (an LM358 reads as $0.099
    instead of its actual $0.25 single-unit price).
    """
    best: list[dict[str, Any]] = []
    best_quantity: int | None = None
    for variation in variations or []:
        pricing = variation.get("StandardPricing")
        if not pricing:
            continue
        lowest = min(entry.get("BreakQuantity") or 0 for entry in pricing)
        if best_quantity is None or lowest < best_quantity:
            best_quantity, best = lowest, pricing
    return _price_breaks(best)


def summarize_search_result(product: dict[str, Any]) -> dict[str, Any]:
    variations = product.get("ProductVariations") or []
    return {
        "digikey_part_number": _variation_part_number(variations),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "manufacturer": (product.get("Manufacturer") or {}).get("Name"),
        "description": (product.get("Description") or {}).get("ProductDescription"),
        "datasheet_url": product.get("DatasheetUrl"),
        "product_url": product.get("ProductUrl"),
        "unit_price": product.get("UnitPrice"),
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
            "digikey_part_number": v.get("DigiKeyProductNumber"),
            "package_type": (v.get("PackageType") or {}).get("Name"),
            "quantity_available": v.get("QuantityAvailableforPackageType"),
            "minimum_order_quantity": v.get("MinimumOrderQuantity"),
            "price_breaks": _price_breaks(v.get("StandardPricing") or []),
        }
        for v in variations
    ]
    return {
        "digikey_part_number": _variation_part_number(variations),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "manufacturer": (product.get("Manufacturer") or {}).get("Name"),
        "description": description.get("ProductDescription"),
        "detailed_description": description.get("DetailedDescription"),
        "datasheet_url": product.get("DatasheetUrl"),
        "product_url": product.get("ProductUrl"),
        "category": (product.get("Category") or {}).get("Name"),
        "parameters": parameters,
        "unit_price": product.get("UnitPrice"),
        "quantity_available": product.get("QuantityAvailable"),
        "price_breaks": _best_variation_pricing(variations),
        "variations": variation_summaries,
    }


def summarize_pricing(payload: dict[str, Any]) -> dict[str, Any]:
    """Parses the lighter `/pricing` endpoint used by the BOM tool.

    This response is shaped differently from `/productdetails`: matches come back in a
    `ProductPricings` list with no `Product` wrapper, and its product-level
    `QuantityAvailable` is null in practice, so stock is taken from the package-type
    variations instead.
    """
    pricings = payload.get("ProductPricings") or []
    product = pricings[0] if pricings else {}
    variations = product.get("ProductVariations") or []

    quantity_available = product.get("QuantityAvailable")
    if quantity_available is None:
        per_package = [
            v.get("QuantityAvailableforPackageType")
            for v in variations
            if isinstance(v.get("QuantityAvailableforPackageType"), int)
        ]
        quantity_available = max(per_package) if per_package else None

    price_breaks = _best_variation_pricing(variations)
    return {
        "digikey_part_number": _variation_part_number(variations),
        "manufacturer_part_number": product.get("ManufacturerProductNumber"),
        "description": (product.get("Description") or {}).get("ProductDescription"),
        "quantity_available": quantity_available,
        "unit_price": price_breaks[0]["unit_price"] if price_breaks else None,
        "price_breaks": price_breaks,
    }
