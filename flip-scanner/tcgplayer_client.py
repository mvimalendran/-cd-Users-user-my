"""
tcgplayer_client.py

Small wrapper around the TCGPlayer API used to pull a "reference resale
price" for cards/sealed product that have `use_tcgplayer_price: true` in
watchlist.json.

TCGPlayer's API works in two steps:
  1. Catalog search - find the numeric "product ID" for a card/product name.
  2. Pricing lookup - given a product ID, get its current market/low/mid price.

Step 1 is slow and quota-limited, so we cache the name -> product ID mapping
in tcgplayer_cache.json and only hit the Catalog endpoint again if a name
isn't already cached.

Docs: https://docs.tcgplayer.com/
"""

import json
import os
import time
from pathlib import Path

import requests

CACHE_FILE = Path(__file__).parent / "tcgplayer_cache.json"
TOKEN_URL = "https://api.tcgplayer.com/token"
API_BASE = "https://api.tcgplayer.com"

# TCGPlayer "categoryId" values for the games we care about. These rarely
# change, but if a lookup ever comes back empty, double check the current
# IDs by calling GET {API_BASE}/catalog/categories with your token.
CATEGORY_IDS = {
    "Pokemon": 3,
    "DBZ": 85,  # Dragon Ball Super Card Game
}


class TCGPlayerClient:
    """Handles auth, catalog search, and pricing lookups against TCGPlayer."""

    def __init__(self):
        self.client_id = os.environ.get("TCGPLAYER_CLIENT_ID")
        self.client_secret = os.environ.get("TCGPLAYER_CLIENT_SECRET")
        self._bearer_token = None
        self._token_expires_at = 0
        self._cache = self._load_cache()

    # -- Caching -------------------------------------------------------

    def _load_cache(self):
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save_cache(self):
        with open(CACHE_FILE, "w") as f:
            json.dump(self._cache, f, indent=2)

    # -- Auth ------------------------------------------------------------

    def _ensure_token(self):
        """Fetch a new bearer token if we don't have one or it's expired."""
        if self._bearer_token and time.time() < self._token_expires_at:
            return

        if not self.client_id or not self.client_secret:
            raise RuntimeError(
                "TCGPLAYER_CLIENT_ID / TCGPLAYER_CLIENT_SECRET are not set in .env"
            )

        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        self._bearer_token = data["access_token"]
        # expires_in is in seconds; refresh a little early to be safe.
        self._token_expires_at = time.time() + int(data.get("expires_in", 1200)) - 60

    def _auth_headers(self):
        self._ensure_token()
        return {
            "Authorization": f"bearer {self._bearer_token}",
            "Accept": "application/json",
        }

    # -- Catalog search ---------------------------------------------------

    def _find_product_id(self, name, category):
        """Look up a TCGPlayer product ID for `name`, using the cache first."""
        cache_key = f"{category}:{name.lower().strip()}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        category_id = CATEGORY_IDS.get(category)
        if category_id is None:
            print(f"  [tcgplayer] No known categoryId for category '{category}', skipping.")
            return None

        url = f"{API_BASE}/catalog/products"
        params = {
            "productName": name,
            "categoryId": category_id,
            "limit": 1,
            "getExtendedFields": "false",
        }

        try:
            response = requests.get(url, headers=self._auth_headers(), params=params, timeout=15)
            response.raise_for_status()
            results = response.json().get("results", [])
        except requests.RequestException as exc:
            print(f"  [tcgplayer] Catalog search failed for '{name}': {exc}")
            return None

        if not results:
            print(f"  [tcgplayer] No catalog match found for '{name}'.")
            return None

        product_id = results[0]["productId"]
        self._cache[cache_key] = product_id
        self._save_cache()
        return product_id

    # -- Pricing -----------------------------------------------------------

    def _get_market_price(self, product_id):
        """Return the best available price (market > mid > low) for a product."""
        url = f"{API_BASE}/pricing/product/{product_id}"
        try:
            response = requests.get(url, headers=self._auth_headers(), timeout=15)
            response.raise_for_status()
            results = response.json().get("results", [])
        except requests.RequestException as exc:
            print(f"  [tcgplayer] Pricing lookup failed for product {product_id}: {exc}")
            return None

        if not results:
            return None

        # A product can have multiple price points (e.g. Normal vs Holofoil,
        # or per-item vs per-sealed-box). Prefer the first entry that has a
        # market price, falling back to mid/low.
        for entry in results:
            price = entry.get("marketPrice") or entry.get("midPrice") or entry.get("lowPrice")
            if price:
                return round(float(price), 2)

        return None

    # -- Public API ----------------------------------------------------------

    def get_reference_price(self, name, category):
        """
        Return a current reference resale price for `name`/`category`, or
        None if it couldn't be found (caller should fall back to the manual
        reference_resale_price from watchlist.json).
        """
        product_id = self._find_product_id(name, category)
        if product_id is None:
            return None
        return self._get_market_price(product_id)
