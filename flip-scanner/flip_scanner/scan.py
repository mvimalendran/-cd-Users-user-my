"""
Core orchestration for a single scan run:

  1. For every category (Pokemon, DBZ/DBS) run its broad "all sets" queries
     plus the priority watchlist terms for that category.
  2. For each eBay listing found (already price-filtered to $50-200 by the
     eBay client), fuzzy-match it against the TCGPlayer catalog and pull a
     market price.
  3. Compute net margin after fees; log anything >=20% margin to the hits
     store, tagged high/low confidence.
  4. Batch-email any new high-confidence hits.
  5. Regenerate the static viewer's hits.json.

No interactive prompts - safe to run unattended from cron. Errors are
logged to data/scanner_errors.log so a bad run never fails silently.
"""

import logging
import sys
import traceback
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import List

from .alerting import send_alert_email
from .config import ERROR_LOG_PATH, RUN_LOG_PATH, load_config
from .ebay_client import EbayClient
from .matching import calculate_margin_pct, is_sealed_listing, match_listing
from .storage import Hit, HitsStore, PriceCache
from .tcgplayer_client import TCGPlayerClient
from .viewer.generate import write_hits_json

logger = logging.getLogger("flip_scanner")


def setup_logging():
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(console)

    run_log = RotatingFileHandler(RUN_LOG_PATH, maxBytes=2_000_000, backupCount=3)
    run_log.setLevel(logging.INFO)
    run_log.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(run_log)

    # Errors/failures always land here too, so a bad cron run is never
    # silent - check this file first when a scheduled run misbehaves.
    error_log = RotatingFileHandler(ERROR_LOG_PATH, maxBytes=2_000_000, backupCount=5)
    error_log.setLevel(logging.ERROR)
    error_log.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(error_log)


def build_queries_for_category(category_cfg, watchlist) -> List[str]:
    queries = list(category_cfg.broad_queries)
    for entry in watchlist:
        if entry.category != category_cfg.key:
            continue
        # Bias the search toward the game so a bare set/card name doesn't
        # pull in unrelated listings.
        queries.append(f"{entry.term} {category_cfg.label}")
    return queries


def run_scan() -> int:
    """Runs one full scan. Returns the number of new hits logged."""
    config = load_config()
    price_cache = PriceCache()
    hits_store = HitsStore()
    ebay = EbayClient(config)
    tcgplayer = TCGPlayerClient(config, price_cache)

    scanned_at = datetime.now(timezone.utc).isoformat()
    logger.info("=== flip-scanner run started %s ===", scanned_at)
    logger.info(
        "Price range $%.0f-$%.0f | fee %.1f%% | min margin for a hit %.1f%%",
        config.price_min, config.price_max, config.fee_pct, config.min_margin_pct,
    )

    new_hits = []

    for category_key, category_cfg in config.categories.items():
        queries = build_queries_for_category(category_cfg, config.priority_watchlist)
        logger.info("[%s] Searching %d quer(y/ies)...", category_cfg.label, len(queries))

        listings = ebay.search_many(queries, limit_per_query=config.ebay_results_per_query)
        logger.info("[%s] %d unique listing(s) in range.", category_cfg.label, len(listings))

        for listing in listings:
            if hits_store.already_seen(listing["item_id"]):
                continue
            if not (config.price_min <= listing["price"] <= config.price_max):
                continue

            try:
                match = match_listing(
                    tcgplayer, listing, category_cfg.tcgplayer_category_id, config.match_confidence_threshold
                )
            except Exception:
                logger.exception("Matching failed for listing %r", listing.get("title"))
                continue

            margin_pct = calculate_margin_pct(match.market_price, listing["price"], config.fee_pct)
            if margin_pct is None or margin_pct < config.min_margin_pct:
                continue

            hit = Hit(
                timestamp=scanned_at,
                ebay_item_id=listing["item_id"],
                title=listing["title"],
                category=category_key,
                listing_price=listing["price"],
                currency=listing["currency"],
                condition=listing["condition"],
                listing_url=listing["url"],
                matched_product_id=match.product_id,
                matched_product_name=match.product_name,
                market_price=match.market_price,
                margin_pct=round(margin_pct, 2),
                confidence=match.confidence,
                match_score=round(match.score, 1),
                matched_query=listing["matched_query"],
            )

            if hits_store.add_hit(hit):
                new_hits.append(hit)
                kind = "sealed" if is_sealed_listing(listing["title"]) else "single"
                logger.info(
                    "  HIT [%s/%s] %s -> $%.2f (market $%.2f, %.1f%% margin) %s",
                    category_key, kind, listing["title"][:70], listing["price"],
                    match.market_price, margin_pct, listing["url"],
                )

    logger.info("Scan complete: %d new hit(s) logged.", len(new_hits))

    alertable = hits_store.unalerted_high_confidence_hits()
    if send_alert_email(config, alertable):
        hits_store.mark_alerted([row["id"] for row in alertable])

    write_hits_json(hits_store.all_hits())
    logger.info("=== flip-scanner run finished ===")
    return len(new_hits)


def main():
    setup_logging()
    try:
        run_scan()
    except Exception:
        logger.error("Scan run failed:\n%s", traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
