"""
scanner.py

The main daily job. For every item in watchlist.json:
  1. Figure out a "reference resale price" (live TCGPlayer price, or the
     manual fallback price from the watchlist).
  2. Pull current eBay listings for that item.
  3. Calculate the net margin for each listing, assuming you buy it on eBay
     and resell it at the reference price.
  4. Any listing at MIN_MARGIN_PCT or better is a "hit" - it gets logged to
     hits_log.json and included in the summary email.

Run manually with:
    python scanner.py

Or schedule it - see SCHEDULING.md for cron / launchd / Task Scheduler setup.
"""

import json
import os
import smtplib
from datetime import datetime, timezone
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv

from ebay_client import EbayClient
from tcgplayer_client import TCGPlayerClient

load_dotenv()

BASE_DIR = Path(__file__).parent
WATCHLIST_FILE = BASE_DIR / "watchlist.json"
HITS_LOG_FILE = BASE_DIR / "hits_log.json"

FEE_PCT = float(os.environ.get("FEE_PCT", 13))
MIN_MARGIN_PCT = float(os.environ.get("MIN_MARGIN_PCT", 20))
EBAY_RESULTS_LIMIT = int(os.environ.get("EBAY_RESULTS_LIMIT", 20))


# -- Data loading / saving -------------------------------------------------------

def load_watchlist():
    with open(WATCHLIST_FILE, "r") as f:
        return json.load(f)


def load_hits_log():
    if HITS_LOG_FILE.exists():
        with open(HITS_LOG_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []


def save_hits_log(hits_log):
    with open(HITS_LOG_FILE, "w") as f:
        json.dump(hits_log, f, indent=2)


# -- Core math -------------------------------------------------------------

def calculate_net_margin_pct(resale_price, listing_price, fee_pct=FEE_PCT):
    """
    Net margin %, assuming you buy at `listing_price` and sell at
    `resale_price` after marketplace fees of `fee_pct`.
    """
    if listing_price <= 0:
        return 0.0
    net_proceeds = resale_price * (1 - fee_pct / 100)
    return ((net_proceeds - listing_price) / listing_price) * 100


# -- Reference pricing -------------------------------------------------------

def get_reference_price(item, tcgplayer_client):
    """
    Return (price, source) for a watchlist item, preferring a fresh
    TCGPlayer lookup when the item asks for it, and falling back to the
    manual reference_resale_price otherwise (or if the lookup fails).
    """
    if item.get("use_tcgplayer_price"):
        price = tcgplayer_client.get_reference_price(item["name"], item["category"])
        if price is not None:
            return price, "tcgplayer"
        print(f"  [scanner] TCGPlayer price unavailable for '{item['name']}', using manual fallback.")

    manual_price = item.get("reference_resale_price")
    if manual_price is None:
        print(f"  [scanner] No reference price available for '{item['name']}' - skipping.")
        return None, None
    return float(manual_price), "manual"


# -- Email -------------------------------------------------------------

def send_alert_email(hits):
    """Send a summary email of today's hits. No-op if there are no hits."""
    if not hits:
        return

    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")
    to_email = os.environ.get("ALERT_TO_EMAIL")
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))

    if not (smtp_user and smtp_pass and to_email):
        print("  [email] SMTP_USER / SMTP_PASS / ALERT_TO_EMAIL not fully set - skipping email.")
        return

    lines = [f"flip-scanner found {len(hits)} deal(s) today:\n"]
    for hit in hits:
        lines.append(
            f"- {hit['name']} ({hit['category']}) — ${hit['listing_price']:.2f} on "
            f"{hit['platform']}, {hit['margin_pct']:.1f}% margin\n  {hit['listing_url']}"
        )
    body = "\n\n".join(lines)

    msg = MIMEText(body)
    msg["Subject"] = f"flip-scanner: {len(hits)} deal(s) found today"
    msg["From"] = smtp_user
    msg["To"] = to_email

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [to_email], msg.as_string())
        print(f"  [email] Sent alert to {to_email}.")
    except smtplib.SMTPException as exc:
        print(f"  [email] Failed to send alert: {exc}")


# -- Main scan -------------------------------------------------------------

def scan():
    watchlist = load_watchlist()
    hits_log = load_hits_log()
    tcgplayer_client = TCGPlayerClient()
    ebay_client = EbayClient()

    new_hits = []
    scanned_at = datetime.now(timezone.utc).isoformat()

    print(f"flip-scanner run started {scanned_at}")
    print(f"Fee: {FEE_PCT}% | Min margin for a hit: {MIN_MARGIN_PCT}%\n")

    for item in watchlist:
        print(f"Scanning: {item['name']} ({item['category']}/{item['item_type']})")

        resale_price, source = get_reference_price(item, tcgplayer_client)
        if resale_price is None:
            continue
        print(f"  Reference resale price: ${resale_price:.2f} (source: {source})")

        listings = ebay_client.search_listings(item["ebay_search_query"], limit=EBAY_RESULTS_LIMIT)
        print(f"  Found {len(listings)} eBay listing(s).")

        max_buy_price = item.get("max_buy_price")

        for listing in listings:
            if max_buy_price is not None and listing["price"] > max_buy_price:
                continue

            margin_pct = calculate_net_margin_pct(resale_price, listing["price"])

            if margin_pct >= MIN_MARGIN_PCT:
                hit = {
                    "timestamp": scanned_at,
                    "name": item["name"],
                    "category": item["category"],
                    "platform": "eBay",
                    "listing_price": listing["price"],
                    "reference_resale_price": resale_price,
                    "margin_pct": round(margin_pct, 2),
                    "listing_url": listing["url"],
                    "status": "new",
                }
                new_hits.append(hit)
                print(f"  HIT: ${listing['price']:.2f} -> {margin_pct:.1f}% margin — {listing['url']}")

        print()

    if new_hits:
        hits_log.extend(new_hits)
        save_hits_log(hits_log)

    # -- Console summary -------------------------------------------------------
    print("=" * 60)
    print(f"Scan complete: {len(new_hits)} hit(s) at {MIN_MARGIN_PCT}%+ net margin.")
    for hit in new_hits:
        print(
            f"  - {hit['name']}: ${hit['listing_price']:.2f} "
            f"({hit['margin_pct']:.1f}% margin) — {hit['listing_url']}"
        )
    print("=" * 60)

    send_alert_email(new_hits)


if __name__ == "__main__":
    scan()
