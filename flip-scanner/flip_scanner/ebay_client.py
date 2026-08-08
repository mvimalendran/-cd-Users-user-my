"""
Thin wrapper around eBay's Browse API (item_summary/search).

Auth: OAuth2 "client credentials" grant using a Production keyset
(Client ID + Cert ID) - app-level, read-only access, no user login needed.

Docs:
  Auth:   https://developer.ebay.com/api-docs/static/oauth-client-credentials-grant.html
  Search: https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search
"""

import logging
import time
from typing import Dict, Iterable, List, Optional

import requests

from .config import Config

logger = logging.getLogger("flip_scanner.ebay")

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
OAUTH_SCOPE = "https://api.ebay.com/oauth/api_scope"

MAX_RETRIES = 3
PAGE_SIZE = 50  # eBay's max per page for item_summary/search


class EbayClient:
    """Handles OAuth + searching against eBay's Browse API."""

    def __init__(self, config: Config):
        self.config = config
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0

    # -- Auth ------------------------------------------------------------

    def _ensure_token(self):
        if self._access_token and time.time() < self._token_expires_at:
            return

        if not self.config.ebay_client_id or not self.config.ebay_client_secret:
            raise RuntimeError("EBAY_CLIENT_ID / EBAY_CLIENT_SECRET are not set in .env")

        response = requests.post(
            TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": OAUTH_SCOPE},
            auth=(self.config.ebay_client_id, self.config.ebay_client_secret),
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        self._access_token = data["access_token"]
        self._token_expires_at = time.time() + int(data.get("expires_in", 7200)) - 60
        logger.info("Fetched new eBay OAuth token, valid ~%ss", data.get("expires_in"))

    def _auth_headers(self) -> Dict[str, str]:
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self._access_token}",
            "X-EBAY-C-MARKETPLACE-ID": self.config.ebay_marketplace_id,
        }

    # -- Search ------------------------------------------------------------

    def search_listings(self, query: str, limit: Optional[int] = None) -> List[dict]:
        """
        Search active eBay listings for `query`, restricted to the configured
        price range. Returns normalized dicts, capped at `limit` results
        (defaults to config.ebay_results_per_query).
        """
        limit = limit or self.config.ebay_results_per_query
        price_filter = f"price:[{self.config.price_min:g}..{self.config.price_max:g}]"
        params = {
            "q": query,
            "filter": f"{price_filter},priceCurrency:USD,buyingOptions:{{FIXED_PRICE|AUCTION}}",
            "sort": "price",
            "limit": min(limit, PAGE_SIZE),
        }

        listings: List[dict] = []
        offset = 0

        while len(listings) < limit:
            params["offset"] = offset
            page = self._search_page(params)
            if page is None:
                break

            items = page.get("itemSummaries", [])
            if not items:
                break

            for item in items:
                listings.append(self._normalize_item(item, query))
                if len(listings) >= limit:
                    break

            total = page.get("total", 0)
            offset += len(items)
            if offset >= total:
                break

        return listings

    def search_many(self, queries: Iterable[str], limit_per_query: Optional[int] = None) -> List[dict]:
        """Run `search_listings` for each query and dedupe by eBay item id."""
        seen_ids = set()
        combined: List[dict] = []

        for query in queries:
            try:
                results = self.search_listings(query, limit=limit_per_query)
            except requests.RequestException as exc:
                logger.error("eBay search failed for query %r: %s", query, exc)
                continue

            for item in results:
                if item["item_id"] and item["item_id"] in seen_ids:
                    continue
                seen_ids.add(item["item_id"])
                combined.append(item)

        return combined

    def _search_page(self, params: dict) -> Optional[dict]:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = requests.get(
                    SEARCH_URL, headers=self._auth_headers(), params=params, timeout=15
                )

                if response.status_code == 429:
                    wait = 2 ** attempt
                    logger.warning("eBay rate limited, retrying in %ss", wait)
                    time.sleep(wait)
                    continue

                response.raise_for_status()
                return response.json()

            except requests.RequestException as exc:
                logger.warning(
                    "eBay search request failed (attempt %s/%s) for %r: %s",
                    attempt, MAX_RETRIES, params.get("q"), exc,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(2 ** attempt)

        logger.error("Giving up on eBay query %r after %s attempts", params.get("q"), MAX_RETRIES)
        return None

    @staticmethod
    def _normalize_item(item: dict, matched_query: str) -> dict:
        price_info = item.get("price", {})
        return {
            "item_id": item.get("itemId", ""),
            "title": item.get("title", ""),
            "price": float(price_info.get("value", 0)),
            "currency": price_info.get("currency", "USD"),
            "url": item.get("itemWebUrl", ""),
            "buying_option": (item.get("buyingOptions") or ["UNKNOWN"])[0],
            "condition": item.get("condition", "Unknown"),
            "seller_username": (item.get("seller") or {}).get("username", ""),
            "image_url": (item.get("image") or {}).get("imageUrl", ""),
            "matched_query": matched_query,
        }
