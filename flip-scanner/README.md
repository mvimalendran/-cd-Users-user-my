# flip-scanner

Scans eBay for underpriced Pokemon TCG and Dragon Ball Z/Super trading
cards (singles + sealed product), cross-references matches against
TCGPlayer market prices, and flags listings with a net resale margin of
20%+ after fees. Built to run unattended from cron with no interactive
prompts.

```
flip_scanner/
  config.py            # loads .env + config/config.json
  ebay_client.py        # eBay Browse API (OAuth2 client credentials)
  tcgplayer_client.py   # TCGPlayer Catalog + Pricing (OAuth2, disk-cached token)
  matching.py            # fuzzy-matches eBay titles -> TCGPlayer products, margin math
  storage.py              # SQLite: hits log (append-only) + price/catalog cache
  alerting.py             # batched SMTP summary email
  scan.py                  # orchestrates a full run
  viewer/                  # static dashboard (index.html + tiny http.server)
scan.py                   # `python scan.py` cron entry point
view_hits.py              # `python view_hits.py` local dashboard
config/config.example.json
.env.example
```

## 1. Setup

```bash
git clone <this repo>
cd flip-scanner
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
# or, for the `flip-scanner` / `flip-scanner-viewer` console commands:
pip install -e .

cp .env.example .env
cp config/config.example.json config/config.json
```

Requires Python 3.9+.

## 2. Credential config (`.env`)

Copy `.env.example` to `.env` and fill in:

| Variable | Where to get it |
|---|---|
| `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET` | [developer.ebay.com](https://developer.ebay.com/) -> Application Keys -> **Production** keyset. `EBAY_CLIENT_ID` = App ID (Client ID), `EBAY_CLIENT_SECRET` = Cert ID. The Browse API uses the OAuth2 client-credentials grant, so no user login/consent step is needed. |
| `TCGPLAYER_PUBLIC_KEY`, `TCGPLAYER_PRIVATE_KEY` | [docs.tcgplayer.com](https://docs.tcgplayer.com/) developer application. TCGPlayer calls these "Public Key" / "Private Key" - they're a standard OAuth2 client_id / client_secret pair. **Approval is not instant** - apply well ahead of when you need it. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `ALERT_TO_EMAIL` | Any SMTP account. For Gmail: enable 2FA, then create an **App Password** (Google Account -> Security -> App passwords) and use that as `SMTP_PASS`, not your normal login password. `SMTP_USER` and `ALERT_TO_EMAIL` can be the same address. |

`.env` is gitignored - never commit it.

## 3. Configuration (`config/config.json`)

Copy `config/config.example.json` to `config/config.json` and edit as
needed. This controls everything the credentials don't:

```json
{
  "fee_pct": 13,
  "price_min": 50,
  "price_max": 200,
  "min_margin_pct": 20,
  "categories": {
    "pokemon": { "broad_queries": [...], "tcgplayer_category_id": 3 },
    "dbz":     { "broad_queries": [...], "tcgplayer_category_id": 85 }
  },
  "priority_watchlist": [
    { "term": "Destined Rivals", "category": "pokemon", "type": "set" },
    { "term": "Ascendant Heroes", "category": "pokemon", "type": "set" },
    { "term": "Perfect Order", "category": "dbz", "type": "set" },
    { "term": "Cynthia's Spiritomb", "category": "pokemon", "type": "single" },
    { "term": "Greninja Illustration Rare", "category": "pokemon", "type": "single" }
  ]
}
```

- `fee_pct` - resale platform fee %, used in the margin formula.
- `price_min` / `price_max` - eBay listing price filter.
- `min_margin_pct` - minimum net margin % to log a listing as a "hit".
- `match_confidence_threshold` - fuzzy-match score (0-100) below which a
  TCGPlayer match is tagged `low` confidence instead of `high`.
- `categories.*.broad_queries` - runs across **all sets**, not just the
  watchlist below.
- `priority_watchlist` - specific sets/singles to search for explicitly, in
  addition to the broad category queries (each entry is combined with its
  category label into an eBay search term).

## 4. Running manually

```bash
python scan.py
```

This is the full pipeline: search eBay (broad + watchlist) -> fuzzy-match
against TCGPlayer -> compute margin -> log hits >= `min_margin_pct` to
`data/hits.db` -> email a batch summary of new **high-confidence** hits ->
regenerate `data/hits.json` for the viewer. It prints a run summary to
stdout and never prompts for input.

View results:

```bash
python view_hits.py
# open http://localhost:8000
```

The dashboard is a static page (`flip_scanner/viewer/static/index.html`)
fetching `hits.json` from a tiny built-in HTTP server (no Flask needed) -
sortable by any column (click a header), filterable by confidence and
category, with a direct link to each eBay listing.

## 5. How matching + margin works

1. eBay title is cleaned (shipping/condition noise stripped) and reduced to
   a short catalog search query.
2. That query hits TCGPlayer's Catalog endpoint for candidate products in
   the right category (Pokemon / Dragon Ball Super).
3. Candidates are fuzzy-scored (`rapidfuzz`) against the cleaned title;
   the best match's Pricing data (market > mid > low price) is pulled,
   cached locally, and used as the resale reference price.
4. Margin: `((market_price * (1 - fee_pct/100)) - listing_price) / listing_price * 100`.
5. Listings at `min_margin_pct` or better are logged as hits. If the match
   score is under `match_confidence_threshold`, or there's no usable
   TCGPlayer price data, the listing is **still logged** but flagged
   `confidence: "low"` instead of being dropped.
6. Only new **high-confidence** hits trigger an email, batched into one
   message per run (never one email per listing).

## 6. Scheduling (cron)

`scan.py` is designed to run non-interactively and log everything, so it's
safe to cron directly:

```bash
crontab -e
```

Run every 2 hours:

```cron
0 */2 * * * cd /path/to/flip-scanner && /path/to/flip-scanner/venv/bin/python scan.py >> data/cron.out 2>&1
```

Notes:

- Use the venv's absolute `python` path (`which python` while the venv is
  active) - cron doesn't source your shell profile or activate venvs.
- `cd` into the project directory first so relative paths (`.env`,
  `config/`, `data/`) resolve correctly.
- Errors/failures are always written to `data/scanner_errors.log`
  regardless of cron - check that file first if a scheduled run seems to
  have done nothing. A bad run exits non-zero rather than failing silently.
- `data/scanner_run.log` has the full run history (rotates at ~2MB,
  keeps 3 backups); `scanner_errors.log` rotates similarly (5 backups).
- macOS: `launchd` works too if you'd rather not use cron - the invocation
  is identical (call `scan.py` with the venv's Python on a `StartInterval`).

## 7. Facebook Marketplace & retail restocks - not automated

Facebook Marketplace and general retail restocks (Target, Walmart, Best
Buy, LGS sites, etc.) have **no usable public API**, so `flip-scanner`
intentionally doesn't try to scrape them - scraping retail/Marketplace
sites is brittle, against most sites' ToS, and gets IPs blocked quickly.

- For retail MSRP restocks, use **[NowInStock.net](https://nowinstock.net/)**
  as a free complement - it's a community-run stock tracker with email
  alerts for Pokemon TCG and (with thinner coverage) Dragon Ball Super
  product.
- For Facebook Marketplace and a more detailed eBay saved-search setup
  (for faster-than-cron alerts), see [MANUAL_ALERTS.md](MANUAL_ALERTS.md).

## Development

```bash
python -m unittest discover -s tests -v
```
