from typing import Any
from urllib.parse import quote

import httpx

from . import models
from .auth import DigiKeyAuth
from .config import DigiKeyConfig
from .ratelimit import RateLimiter, request_with_backoff


class DigiKeyNotFoundError(RuntimeError):
    pass


class DigiKeyApiError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class DigiKeyClient:
    def __init__(self, config: DigiKeyConfig, transport: httpx.BaseTransport | None = None):
        self._config = config
        self._auth = DigiKeyAuth(config)
        self.rate_limiter = RateLimiter()
        self._http = httpx.AsyncClient(timeout=30.0, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def verify_auth(self) -> None:
        """Fetches a token to confirm credentials work, without hitting a product endpoint."""
        await self._auth.get_token(self._http)

    async def verify_product_access(self) -> None:
        """Issues the smallest possible product query to confirm the app's entitlement
        is actually honored.

        A successful token fetch does not imply this. DigiKey's sandbox mints valid
        client_credentials tokens and then 403s every product endpoint, so checking
        auth alone reports healthy while nothing works.
        """
        await self._request(
            "POST",
            "/products/v4/search/keyword",
            json={"Keywords": "LM358", "Limit": 1, "Offset": 0},
        )

    async def _headers(self) -> dict[str, str]:
        token = await self._auth.get_token(self._http)
        return {
            "Authorization": f"Bearer {token}",
            "X-DIGIKEY-Client-Id": self._config.client_id,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-DIGIKEY-Locale-Site": self._config.locale_site,
            "X-DIGIKEY-Locale-Language": self._config.locale_language,
            "X-DIGIKEY-Locale-Currency": self._config.locale_currency,
        }

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = {**await self._headers(), **kwargs.pop("headers", {})}
        url = f"{self._config.base_url}{path}"

        async def send() -> httpx.Response:
            return await self._http.request(method, url, headers=headers, **kwargs)

        response = await request_with_backoff(self.rate_limiter, send)

        if response.status_code == 404:
            raise DigiKeyNotFoundError(f"No product found for {path}")
        if response.status_code >= 400:
            raise DigiKeyApiError(
                f"DigiKey API error {response.status_code} for {path}: {response.text}",
                status_code=response.status_code,
            )
        return response.json()

    async def search_keyword(
        self,
        keyword: str,
        limit: int = 10,
        manufacturer_id: int | None = None,
        category_id: int | None = None,
    ) -> dict[str, Any]:
        filters: dict[str, Any] = {}
        if manufacturer_id is not None:
            filters["ManufacturerFilter"] = [{"Id": str(manufacturer_id)}]
        if category_id is not None:
            filters["CategoryFilter"] = [{"Id": str(category_id)}]

        body: dict[str, Any] = {"Keywords": keyword, "Limit": limit, "Offset": 0}
        if filters:
            body["FilterOptionsRequest"] = filters

        payload = await self._request("POST", "/products/v4/search/keyword", json=body)
        products = payload.get("Products") or []
        return {
            "product_count": payload.get("ProductsCount", len(products)),
            "products": [models.summarize_search_result(p) for p in products],
        }

    async def get_product_details(self, part_number: str) -> dict[str, Any]:
        path = f"/products/v4/search/{quote(part_number, safe='')}/productdetails"
        payload = await self._request("GET", path)
        product = payload.get("Product") or payload
        return models.summarize_product_details(product)

    async def get_pricing(self, part_number: str) -> dict[str, Any]:
        """Uses the lighter `/pricing` endpoint to conserve DigiKey's daily
        request quota when full specs aren't needed (the BOM tool's default).
        """
        path = f"/products/v4/search/{quote(part_number, safe='')}/pricing"
        payload = await self._request("GET", path)
        return models.summarize_pricing(payload)
