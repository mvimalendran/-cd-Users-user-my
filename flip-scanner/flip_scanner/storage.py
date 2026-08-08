"""
Local persistence: SQLite for the TCGPlayer price/catalog cache and for the
append-only hits log. Both live under DATA_DIR (default ./data), which is
gitignored - this is purely local runtime state.
"""

import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import HITS_DB_PATH, PRICE_CACHE_DB_PATH

PRICE_CACHE_TTL_SECONDS = 24 * 60 * 60  # refresh a product's price at most daily


@contextmanager
def _connect(db_path: Path):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# --- Price / catalog cache ---------------------------------------------------


class PriceCache:
    """
    Caches TCGPlayer catalog search results (name -> candidate product IDs)
    and product price lookups, so a scan doesn't re-hit TCGPlayer's
    rate-limited Catalog/Pricing endpoints for names it has already resolved
    today.
    """

    def __init__(self, db_path: Path = PRICE_CACHE_DB_PATH):
        self.db_path = db_path
        self._init_schema()

    def _init_schema(self):
        with _connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS catalog_search_cache (
                    cache_key TEXT PRIMARY KEY,
                    results_json TEXT NOT NULL,
                    cached_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS product_price_cache (
                    product_id INTEGER PRIMARY KEY,
                    product_name TEXT,
                    market_price REAL,
                    mid_price REAL,
                    low_price REAL,
                    cached_at REAL NOT NULL
                )
                """
            )

    def get_catalog_search(self, cache_key: str) -> Optional[List[dict]]:
        with _connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT results_json, cached_at FROM catalog_search_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["results_json"])

    def set_catalog_search(self, cache_key: str, results: List[dict]):
        with _connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO catalog_search_cache (cache_key, results_json, cached_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    results_json = excluded.results_json,
                    cached_at = excluded.cached_at
                """,
                (cache_key, json.dumps(results), time.time()),
            )

    def get_price(self, product_id: int, max_age_seconds: float = PRICE_CACHE_TTL_SECONDS) -> Optional[dict]:
        with _connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM product_price_cache WHERE product_id = ?", (product_id,)
            ).fetchone()
        if row is None:
            return None
        if time.time() - row["cached_at"] > max_age_seconds:
            return None
        return dict(row)

    def set_price(self, product_id: int, product_name: str, market_price, mid_price, low_price):
        with _connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO product_price_cache
                    (product_id, product_name, market_price, mid_price, low_price, cached_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    product_name = excluded.product_name,
                    market_price = excluded.market_price,
                    mid_price = excluded.mid_price,
                    low_price = excluded.low_price,
                    cached_at = excluded.cached_at
                """,
                (product_id, product_name, market_price, mid_price, low_price, time.time()),
            )


# --- Hits log ------------------------------------------------------------


@dataclass
class Hit:
    timestamp: str
    ebay_item_id: str
    title: str
    category: str
    listing_price: float
    currency: str
    condition: str
    listing_url: str
    matched_product_id: Optional[int]
    matched_product_name: Optional[str]
    market_price: Optional[float]
    margin_pct: Optional[float]
    confidence: str  # "high" or "low"
    match_score: Optional[float]
    matched_query: str
    alerted: int = 0


class HitsStore:
    """Append-only, timestamped log of every listing that cleared the margin
    threshold. Also tracks which eBay item ids we've already logged/alerted
    on, so re-running the scanner doesn't spam duplicate hits or emails."""

    def __init__(self, db_path: Path = HITS_DB_PATH):
        self.db_path = db_path
        self._init_schema()

    def _init_schema(self):
        with _connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    ebay_item_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    listing_price REAL NOT NULL,
                    currency TEXT NOT NULL,
                    condition TEXT,
                    listing_url TEXT NOT NULL,
                    matched_product_id INTEGER,
                    matched_product_name TEXT,
                    market_price REAL,
                    margin_pct REAL,
                    confidence TEXT NOT NULL,
                    match_score REAL,
                    matched_query TEXT,
                    alerted INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(ebay_item_id)
                )
                """
            )

    def already_seen(self, ebay_item_id: str) -> bool:
        with _connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM hits WHERE ebay_item_id = ?", (ebay_item_id,)
            ).fetchone()
        return row is not None

    def add_hit(self, hit: Hit) -> bool:
        """Insert a hit. Returns False (no-op) if this eBay item was already logged."""
        try:
            with _connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO hits (
                        timestamp, ebay_item_id, title, category, listing_price, currency,
                        condition, listing_url, matched_product_id, matched_product_name,
                        market_price, margin_pct, confidence, match_score, matched_query, alerted
                    ) VALUES (
                        :timestamp, :ebay_item_id, :title, :category, :listing_price, :currency,
                        :condition, :listing_url, :matched_product_id, :matched_product_name,
                        :market_price, :margin_pct, :confidence, :match_score, :matched_query, :alerted
                    )
                    """,
                    asdict(hit),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def unalerted_high_confidence_hits(self) -> List[Dict[str, Any]]:
        with _connect(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM hits
                WHERE alerted = 0 AND confidence = 'high'
                ORDER BY margin_pct DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_alerted(self, hit_ids: List[int]):
        if not hit_ids:
            return
        with _connect(self.db_path) as conn:
            conn.executemany("UPDATE hits SET alerted = 1 WHERE id = ?", [(i,) for i in hit_ids])

    def all_hits(self) -> List[Dict[str, Any]]:
        with _connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM hits ORDER BY timestamp DESC").fetchall()
        return [dict(row) for row in rows]
