"""
Matches a messy eBay listing title to a TCGPlayer catalog product, scores
the confidence of that match, and computes the resale margin.

This is intentionally a lightweight, dependency-light fuzzy matcher
(rapidfuzz token-based scoring) rather than an NLP pipeline - eBay titles
are short and formulaic enough that token-sort/partial-ratio scoring on a
cleaned-up title works well, and it's transparent about *why* a match was
accepted or flagged low-confidence.
"""

import logging
import re
from dataclasses import dataclass
from typing import List, Optional

from rapidfuzz import fuzz

from .config import Config
from .tcgplayer_client import TCGPlayerClient

logger = logging.getLogger("flip_scanner.matching")

# Words/phrases that show up constantly in eBay titles but carry no
# card-identifying information - stripped before both the TCGPlayer catalog
# query and the fuzzy-match comparison.
NOISE_WORDS = [
    "free shipping", "fast shipping", "ships fast", "ships free", "us seller",
    "brand new", "new sealed", "factory sealed", "authentic", "genuine",
    "in stock", "read description", "look", "l@@k", "rare", "hot",
    "fast ship", "same day shipping", "mint condition",
]

# Raw (ungraded) condition abbreviations, mapped to a normalized label.
RAW_CONDITION_PATTERNS = {
    "near mint": "NM", "nm": "NM", "mint": "NM",
    "lightly played": "LP", "lp": "LP",
    "moderately played": "MP", "mp": "MP",
    "heavily played": "HP", "hp": "HP",
    "damaged": "DMG", "poor": "DMG",
}

GRADED_PATTERN = re.compile(r"\b(PSA|BGS|CGC|SGC)\s*[- ]?\s*(\d{1,2}(?:\.\d)?)\b", re.IGNORECASE)

SEALED_KEYWORDS = [
    "booster box", "elite trainer box", "etb", "booster bundle", "booster pack",
    "bundle", "collection box", "tin", "case", "display box", "sealed",
]


@dataclass
class MatchResult:
    product_id: Optional[int]
    product_name: Optional[str]
    market_price: Optional[float]
    score: float  # 0-100 fuzzy match score against the best candidate
    confidence: str  # "high" or "low"
    reason: str  # short human-readable explanation, useful in the viewer/logs


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation noise and known filler phrases."""
    text = title.lower()
    for phrase in NOISE_WORDS:
        text = text.replace(phrase, " ")
    text = re.sub(r"[^\w\s'#-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def detect_condition(title: str) -> str:
    graded = GRADED_PATTERN.search(title)
    if graded:
        return f"{graded.group(1).upper()} {graded.group(2)}"

    lowered = title.lower()
    for phrase, label in RAW_CONDITION_PATTERNS.items():
        if phrase in lowered:
            return label
    return "Ungraded"


def is_sealed_listing(title: str) -> bool:
    lowered = title.lower()
    return any(keyword in lowered for keyword in SEALED_KEYWORDS)


def build_catalog_query(title: str) -> str:
    """
    Reduce a normalized eBay title down to the part most likely to match a
    TCGPlayer product name: drop condition/grading tokens and cap length,
    since TCGPlayer's productName search does substring/keyword matching
    best on a short, focused query.
    """
    text = normalize_title(title)
    text = GRADED_PATTERN.sub(" ", text)
    for phrase in RAW_CONDITION_PATTERNS:
        text = text.replace(phrase, " ")
    text = re.sub(r"\s+", " ", text).strip()
    # Keep it short - long queries tend to return zero catalog hits.
    words = text.split(" ")
    return " ".join(words[:8])


def match_listing(
    client: TCGPlayerClient,
    listing: dict,
    category_id: int,
    confidence_threshold: float,
) -> MatchResult:
    """
    Look up TCGPlayer catalog candidates for this listing's title, fuzzy-
    score them, and return the best match with a confidence flag.

    Confidence is "low" whenever the fuzzy score is under
    `confidence_threshold` OR no market price could be found for the best
    candidate ("price data is thin") - per spec, low-confidence matches are
    still returned rather than dropped.
    """
    title = listing["title"]
    query = build_catalog_query(title)
    if not query:
        return MatchResult(None, None, None, 0.0, "low", "Could not extract a searchable name from title")

    candidates = client.search_products(query, category_id)
    if not candidates:
        return MatchResult(None, None, None, 0.0, "low", f"No TCGPlayer catalog match for '{query}'")

    normalized_title = normalize_title(title)
    scored = []
    for candidate in candidates:
        candidate_name = candidate.get("productName", "")
        score = fuzz.token_sort_ratio(normalized_title, candidate_name.lower())
        # Reward candidates whose name also shows up as a substring/partial
        # match, which handles cases like "... 074/073" card numbers.
        score = max(score, fuzz.partial_ratio(normalized_title, candidate_name.lower()))
        scored.append((score, candidate))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    best_score, best_candidate = scored[0]
    product_id = best_candidate.get("productId")
    product_name = best_candidate.get("productName")

    price_data = client.get_price(product_id, product_name) if product_id else None
    market_price = client.best_price(price_data)

    if best_score < confidence_threshold:
        return MatchResult(
            product_id, product_name, market_price, best_score, "low",
            f"Best catalog match '{product_name}' scored {best_score:.0f} "
            f"(below {confidence_threshold:.0f} threshold)",
        )

    if market_price is None:
        return MatchResult(
            product_id, product_name, None, best_score, "low",
            f"Matched '{product_name}' ({best_score:.0f}) but TCGPlayer has no market price data",
        )

    return MatchResult(
        product_id, product_name, market_price, best_score, "high",
        f"Matched '{product_name}' with {best_score:.0f} confidence",
    )


def calculate_margin_pct(market_price: Optional[float], listing_price: float, fee_pct: float) -> Optional[float]:
    """
    Net margin %, assuming the card is bought at `listing_price` and resold
    at `market_price` after marketplace fees of `fee_pct`:

        margin_pct = ((market_price * (1 - fee_pct/100)) - listing_price) / listing_price * 100
    """
    if market_price is None or listing_price <= 0:
        return None
    net_proceeds = market_price * (1 - fee_pct / 100)
    return ((net_proceeds - listing_price) / listing_price) * 100
