"""
ebay_client.py

Small wrapper around eBay's Browse API (item_summary/search) used to pull
live listings for each watchlist item.

Auth: eBay uses an OAuth 2.0 "client credentials" grant for read-only,
application-level access (no user login needed) - perfect for a scanner
like this.

Docs:
  Auth:   https://developer.ebay.com/api-docs/static/oauth-client-credentials-grant.html
  Search: https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search
"""

import os
import time

import requests

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
OAUTH_SCOPE = "https://api.ebay.com/oauth/api_scope"

MAX_RETRIES = 3
PAGE_SIZE = 20  # eBay caps this fairly high, but we only want ~20 results total


class EbayClient:
    """Handles auth + searching against eBay's Browse API."""

    def __init__(self):
        self.client_id = os.environ.get("EBAY_CLIENT_ID")
        self.client_secret = os.environ.get("EBAY_CLIENT_SECRET")
        self._access_token = None
        self._token_expires_at = 0

    # -- Auth ------------------------------------------------------------

    def _ensure_token(self):
        if self._access_token and time.time() < self._token_expires_at:
            return

        if not self.client_id or not self.client_secret:
            raise RuntimeError("EBAY_CLIENT_ID / EBAY_CLIENT_SECRET are not set in .env")

        response = requests.post(
            TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "client_credentials", "scope": OAUTH_SCOPE},
            auth=(self.client_id, self.client_secret),
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        self._access_token = data["access_token"]
        self._token_expires_at = time.time() + int(data.get("expires_in", 7200)) - 60

    def _auth_headers(self):
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self._access_token}",
            # US marketplace; change if you're sourcing from elsewhere.
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        }

    # -- Search --------------------------------------------------------------

    def search_listings(self, query, limit=20):
        """
        Search active eBay listings for `query`.

        Returns a list of dicts: {title, price, currency, url, buying_option,
        condition}, sorted by price ascending, capped at `limit` results.
        """
        params = {
            "q": query,
            "filter": "buyingOptions:{FIXED_PRICE|AUCTION}",
            "sort": "price",
            "limit": min(limit, PAGE_SIZE),
        }

        listings = []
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
                listings.append(self._normalize_item(item))
                if len(listings) >= limit:
                    break

            # Stop once we've walked past the total result count eBay reports.
            total = page.get("total", 0)
            offset += len(items)
            if offset >= total:
                break

        return listings

    def _search_page(self, params):
        """Fetch one page of search results, retrying on rate limits/errors."""
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = requests.get(
                    SEARCH_URL, headers=self._auth_headers(), params=params, timeout=15
                )

                if response.status_code == 429:
                    wait = 2 ** attempt
                    print(f"  [ebay] Rate limited, retrying in {wait}s...")
                    time.sleep(wait)
                    continue

                response.raise_for_status()
                return response.json()

            except requests.RequestException as exc:
                print(f"  [ebay] Search request failed (attempt {attempt}/{MAX_RETRIES}): {exc}")
                if attempt < MAX_RETRIES:
                    time.sleep(2 ** attempt)

        print(f"  [ebay] Giving up on query '{params.get('q')}' after {MAX_RETRIES} attempts.")
        return None

    @staticmethod
    def _normalize_item(item):
        price_info = item.get("price", {})
        return {
            "title": item.get("title", ""),
            "price": float(price_info.get("value", 0)),
            "currency": price_info.get("currency", "USD"),
            "url": item.get("itemWebUrl", ""),
            "buying_option": (item.get("buyingOptions") or ["UNKNOWN"])[0],
            "condition": item.get("condition", "Unknown"),
        }
