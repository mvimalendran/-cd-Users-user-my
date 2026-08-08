"""
Thin wrapper around the TCGPlayer API (Catalog + Pricing endpoints).

Auth: OAuth2 client-credentials grant using TCGPlayer's "Public Key" /
"Private Key" (== client_id / client_secret). Tokens are valid ~14 days, so
we persist them to disk (data/tcgplayer_token.json) and only re-request one
when it's missing or close to expiry - not on every run.

Catalog search results and price lookups are cached in a local SQLite DB
(via storage.PriceCache) to avoid redundant, rate-limited API calls.

Docs: https://docs.tcgplayer.com/
"""

import json
import logging
import time
from typing import List, Optional

import requests

from .config import Config, TCGPLAYER_TOKEN_PATH
from .storage import PriceCache

logger = logging.getLogger("flip_scanner.tcgplayer")

TOKEN_URL = "https://api.tcgplayer.com/token"
API_BASE = "https://api.tcgplayer.com"

# TCGPlayer tokens are documented as valid for ~14 days. Refresh a bit early
# to avoid edge-of-expiry failures mid-run.
TOKEN_SAFETY_MARGIN_SECONDS = 6 * 60 * 60


class TCGPlayerClient:
    """Handles auth, catalog search, and pricing lookups against TCGPlayer."""

    def __init__(self, config: Config, price_cache: Optional[PriceCache] = None):
        self.config = config
        self.price_cache = price_cache or PriceCache()
        self._bearer_token: Optional[str] = None
        self._token_expires_at: float = 0
        self._load_cached_token()

    # -- Token persistence (14-day validity) --------------------------------

    def _load_cached_token(self):
        if not TCGPLAYER_TOKEN_PATH.exists():
            return
        try:
            with open(TCGPLAYER_TOKEN_PATH, "r") as f:
                data = json.load(f)
            if time.time() < data.get("expires_at", 0) - TOKEN_SAFETY_MARGIN_SECONDS:
                self._bearer_token = data["access_token"]
                self._token_expires_at = data["expires_at"]
                logger.info(
                    "Loaded cached TCGPlayer token, valid until %s",
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._token_expires_at)),
                )
        except (json.JSONDecodeError, OSError, KeyError):
            logger.warning("Could not read cached TCGPlayer token, will request a new one.")

    def _save_cached_token(self):
        TCGPLAYER_TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(TCGPLAYER_TOKEN_PATH, "w") as f:
            json.dump({"access_token": self._bearer_token, "expires_at": self._token_expires_at}, f)

    def _ensure_token(self):
        if self._bearer_token and time.time() < self._token_expires_at - TOKEN_SAFETY_MARGIN_SECONDS:
            return

        if not self.config.tcgplayer_public_key or not self.config.tcgplayer_private_key:
            raise RuntimeError(
                "TCGPLAYER_PUBLIC_KEY / TCGPLAYER_PRIVATE_KEY are not set in .env"
            )

        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": self.config.tcgplayer_public_key,
                "client_secret": self.config.tcgplayer_private_key,
            },
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        self._bearer_token = data["access_token"]
        # TCGPlayer documents ~14-day (1209600s) token life; trust expires_in
        # if given, otherwise assume 14 days.
        expires_in = int(data.get("expires_in", 14 * 24 * 60 * 60))
        self._token_expires_at = time.time() + expires_in
        self._save_cached_token()
        logger.info("Fetched new TCGPlayer OAuth token, valid ~%s days", round(expires_in / 86400, 1))

    def _auth_headers(self):
        self._ensure_token()
        return {
            "Authorization": f"bearer {self._bearer_token}",
            "Accept": "application/json",
        }

    # -- Catalog search ---------------------------------------------------

    def search_products(self, name: str, category_id: int, limit: int = 10) -> List[dict]:
        """
        Search TCGPlayer's catalog for products matching `name` within
        `category_id`. Returns a list of raw product dicts (productId,
        productName, groupId/set info, etc.), cached per (category, name).
        """
        cache_key = f"{category_id}:{name.lower().strip()}"
        cached = self.price_cache.get_catalog_search(cache_key)
        if cached is not None:
            return cached

        url = f"{API_BASE}/catalog/products"
        params = {
            "productName": name,
            "categoryId": category_id,
            "limit": limit,
            "getExtendedFields": "true",
        }

        try:
            response = requests.get(url, headers=self._auth_headers(), params=params, timeout=15)
            response.raise_for_status()
            results = response.json().get("results", [])
        except requests.RequestException as exc:
            logger.error("TCGPlayer catalog search failed for %r: %s", name, exc)
            return []

        self.price_cache.set_catalog_search(cache_key, results)
        return results

    # -- Pricing -----------------------------------------------------------

    def get_price(self, product_id: int, product_name: str = "") -> Optional[dict]:
        """
        Return {"market_price", "mid_price", "low_price"} for `product_id`,
        preferring the local cache. Returns None if no price data exists.
        """
        cached = self.price_cache.get_price(product_id)
        if cached is not None:
            return cached

        url = f"{API_BASE}/pricing/product/{product_id}"
        try:
            response = requests.get(url, headers=self._auth_headers(), timeout=15)
            response.raise_for_status()
            results = response.json().get("results", [])
        except requests.RequestException as exc:
            logger.error("TCGPlayer pricing lookup failed for product %s: %s", product_id, exc)
            return None

        if not results:
            return None

        # A product can have multiple price points (Normal vs Holofoil, 1st
        # Edition, etc.) - prefer whichever entry has the highest-confidence
        # (market) price populated.
        best = None
        for entry in results:
            if entry.get("marketPrice"):
                best = entry
                break
        best = best or results[0]

        price_data = {
            "market_price": best.get("marketPrice"),
            "mid_price": best.get("midPrice"),
            "low_price": best.get("lowPrice"),
        }
        self.price_cache.set_price(
            product_id, product_name, price_data["market_price"], price_data["mid_price"], price_data["low_price"]
        )
        return price_data

    def best_price(self, price_data: Optional[dict]) -> Optional[float]:
        if not price_data:
            return None
        for key in ("market_price", "mid_price", "low_price"):
            value = price_data.get(key)
            if value:
                return round(float(value), 2)
        return None
