"""
Loads .env (credentials + a few numeric overrides) and config/config.json
(fee %, price range, category search terms, priority watchlist) into a
single Config object the rest of the package reads from.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent

load_dotenv(PROJECT_ROOT / ".env")


def _resolve_path(env_var: str, default: str) -> Path:
    raw = os.environ.get(env_var, default)
    path = Path(raw)
    return path if path.is_absolute() else (PROJECT_ROOT / path)


DATA_DIR = _resolve_path("FLIP_SCANNER_DATA_DIR", "data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

HITS_DB_PATH = DATA_DIR / "hits.db"
PRICE_CACHE_DB_PATH = DATA_DIR / "price_cache.db"
TCGPLAYER_TOKEN_PATH = DATA_DIR / "tcgplayer_token.json"
ERROR_LOG_PATH = DATA_DIR / "scanner_errors.log"
RUN_LOG_PATH = DATA_DIR / "scanner_run.log"
VIEWER_HITS_JSON_PATH = DATA_DIR / "hits.json"


@dataclass
class CategoryConfig:
    key: str
    label: str
    tcgplayer_category_id: int
    broad_queries: List[str]


@dataclass
class WatchlistEntry:
    term: str
    category: str
    type: str  # "set" or "single"


@dataclass
class Config:
    fee_pct: float
    price_min: float
    price_max: float
    min_margin_pct: float
    match_confidence_threshold: float
    ebay_results_per_query: int
    ebay_marketplace_id: str
    categories: Dict[str, CategoryConfig]
    priority_watchlist: List[WatchlistEntry]

    # --- credentials, pulled straight from the environment ---
    ebay_client_id: str = field(default="")
    ebay_client_secret: str = field(default="")
    tcgplayer_public_key: str = field(default="")
    tcgplayer_private_key: str = field(default="")
    smtp_host: str = field(default="smtp.gmail.com")
    smtp_port: int = field(default=587)
    smtp_user: str = field(default="")
    smtp_pass: str = field(default="")
    alert_to_email: str = field(default="")

    def category_for(self, key: str) -> CategoryConfig:
        return self.categories[key]


def _load_json_config() -> Dict[str, Any]:
    configured_path = os.environ.get("FLIP_SCANNER_CONFIG", "config/config.json")
    path = Path(configured_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    if not path.exists():
        fallback = PROJECT_ROOT / "config" / "config.example.json"
        if not fallback.exists():
            raise FileNotFoundError(
                f"No config file found at {path} and no config/config.example.json "
                "to fall back to. Copy config/config.example.json to config/config.json "
                "and edit it."
            )
        path = fallback

    with open(path, "r") as f:
        return json.load(f)


def load_config() -> Config:
    raw = _load_json_config()

    categories = {
        key: CategoryConfig(
            key=key,
            label=val["label"],
            tcgplayer_category_id=val["tcgplayer_category_id"],
            broad_queries=list(val.get("broad_queries", [])),
        )
        for key, val in raw.get("categories", {}).items()
    }

    priority_watchlist = [
        WatchlistEntry(term=item["term"], category=item["category"], type=item.get("type", "single"))
        for item in raw.get("priority_watchlist", [])
    ]

    return Config(
        fee_pct=float(raw.get("fee_pct", 13)),
        price_min=float(raw.get("price_min", 50)),
        price_max=float(raw.get("price_max", 200)),
        min_margin_pct=float(raw.get("min_margin_pct", 20)),
        match_confidence_threshold=float(raw.get("match_confidence_threshold", 82)),
        ebay_results_per_query=int(raw.get("ebay_results_per_query", 50)),
        ebay_marketplace_id=raw.get("ebay_marketplace_id", "EBAY_US"),
        categories=categories,
        priority_watchlist=priority_watchlist,
        ebay_client_id=os.environ.get("EBAY_CLIENT_ID", ""),
        ebay_client_secret=os.environ.get("EBAY_CLIENT_SECRET", ""),
        tcgplayer_public_key=os.environ.get("TCGPLAYER_PUBLIC_KEY", ""),
        tcgplayer_private_key=os.environ.get("TCGPLAYER_PRIVATE_KEY", ""),
        smtp_host=os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        smtp_port=int(os.environ.get("SMTP_PORT", 587)),
        smtp_user=os.environ.get("SMTP_USER", ""),
        smtp_pass=os.environ.get("SMTP_PASS", ""),
        alert_to_email=os.environ.get("ALERT_TO_EMAIL", ""),
    )
