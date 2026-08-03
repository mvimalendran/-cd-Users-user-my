# flip-scanner

A daily automated deal-finder for reselling Pokémon and Dragon Ball Z/Super
cards and sealed product. It compares live eBay listing prices against a
reference resale price (pulled from TCGPlayer, or set manually) and flags
anything with a 20%+ net margin after marketplace fees, in the $50-$200
per-item budget range.

## What's in this project

| File | Purpose |
|---|---|
| `watchlist.json` | The list of cards/product you're tracking. Edit this. |
| `tcgplayer_client.py` | Talks to the TCGPlayer API for live market prices. |
| `ebay_client.py` | Talks to the eBay Browse API for live listings. |
| `scanner.py` | The main daily job - run this (or schedule it). |
| `hits_log.json` | Auto-generated log of every deal the scanner has flagged. |
| `view_hits.py` | Local dashboard - `python view_hits.py`, then open `http://localhost:8000`. |
| `SCHEDULING.md` | cron / launchd / Task Scheduler setup so this runs itself daily. |
| `RETAIL_ALERTS.md` | Manual setup for NowInStock.net retail restock alerts. |
| `MARKETPLACE_ALERTS.md` | Manual setup for eBay + Facebook Marketplace saved-search alerts. |

## 1. Install dependencies

```bash
cd flip-scanner
python3 -m venv venv
source venv/bin/activate   # on Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Get your API keys

### eBay Developer API (instant approval)

1. Go to https://developer.ebay.com/ and sign up for a free developer
   account.
2. Once logged in, go to **My Account -> Application Keys** and create a
   keyset. Choose the **Production** keyset (not Sandbox) once you're
   ready to search real, live listings.
3. Copy the **App ID (Client ID)** and **Cert ID (Client Secret)** - you'll
   need both. Approval for basic Browse API access is normally instant.

### TCGPlayer API (approval is NOT instant - apply early)

1. Go to https://docs.tcgplayer.com/ and follow the "Getting Started" /
   API access request process (currently done through their partner
   application form, linked from the docs site).
2. Apply well before you need it - unlike eBay, TCGPlayer approval is
   manually reviewed and can take days. Until you're approved, set
   `use_tcgplayer_price: false` for every watchlist item and rely on your
   manual `reference_resale_price` values instead - the scanner works
   fine without TCGPlayer, it just won't auto-refresh prices.
3. Once approved, copy your **Public Key (Client ID)** and
   **Private Key (Client Secret)**.

### Gmail app password (for email alerts)

Gmail won't accept your normal account password for SMTP from a script.
Instead:

1. Turn on 2-Step Verification on your Google Account (required for app
   passwords): https://myaccount.google.com/security
2. Go to https://myaccount.google.com/apppasswords
3. Create a new app password (name it something like "flip-scanner").
4. Copy the 16-character password it gives you - you'll use this as
   `SMTP_PASS`, **not** your regular Gmail password.

## 3. Configure `.env`

```bash
cp .env.example .env
```

Then open `.env` and fill in:

- `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET`
- `TCGPLAYER_CLIENT_ID` / `TCGPLAYER_CLIENT_SECRET` (can leave as placeholders until approved)
- `SMTP_USER` (your Gmail address), `SMTP_PASS` (the app password above), `ALERT_TO_EMAIL` (where alerts get sent - can be the same address)
- Leave `FEE_PCT`, `MIN_MARGIN_PCT`, `EBAY_RESULTS_LIMIT` as-is unless you want to tune them.

`.env` is only read locally by `scanner.py` / the clients - never commit it.

## 4. Edit `watchlist.json`

Each entry looks like:

```json
{
  "name": "Charizard VMAX Rainbow Rare - Champion's Path",
  "ebay_search_query": "Charizard VMAX Rainbow Rare Champion's Path 074",
  "category": "Pokemon",
  "item_type": "Single",
  "use_tcgplayer_price": true,
  "reference_resale_price": null,
  "max_buy_price": 150
}
```

- `name`: display name, and also what's sent to TCGPlayer's catalog search if `use_tcgplayer_price` is true.
- `ebay_search_query`: the exact search terms used against eBay - tune this to avoid false matches (wrong sets, reprints, etc.).
- `category`: `"Pokemon"` or `"DBZ"` - used to pick the right TCGPlayer category.
- `item_type`: `"Single"`, `"Sealed"`, or `"Bundle"` - informational, shown in the dashboard.
- `use_tcgplayer_price`: `true` to pull a live TCGPlayer market price each run, `false` to always use `reference_resale_price`.
- `reference_resale_price`: manual fallback price (used when `use_tcgplayer_price` is `false`, or if a TCGPlayer lookup fails).
- `max_buy_price`: optional - listings priced above this are skipped entirely, even if the margin looks good.

Add/remove entries freely - it's just a JSON list.

## 5. Run it manually

```bash
python scanner.py
```

This prints a summary to the console, appends any hits to `hits_log.json`,
and emails you a summary if (and only if) it found hits.

## 6. Schedule it to run daily

See **SCHEDULING.md** for copy-pasteable cron (Linux/macOS), launchd
(macOS), and Task Scheduler (Windows) setups for running this every
morning at 8:00 AM Eastern.

## 7. View your deal log

```bash
python view_hits.py
```

Then open http://localhost:8000. It shows your watchlist and every hit
ever logged, with a HIT/PASS/PURCHASED/LOSS badge per entry.

To track a purchase: open `hits_log.json` in a text editor and change that
entry's `"status"` from `"new"` to `"purchased"` (or `"sold"` once you've
flipped it). The dashboard uses that to total up invested $ and estimated
profit, and flags anything that would come out negative as a `LOSS`.

## 8. Don't forget the manual alert channels

The daily scan only catches what's live *at the moment it runs*. For
faster reaction time and to catch sealed-product restocks (which
scanner.py doesn't and can't cover - see below), set up:

- **RETAIL_ALERTS.md** - free NowInStock.net alerts for sealed Pokémon / Dragon Ball Super restocks.
- **MARKETPLACE_ALERTS.md** - eBay + Facebook Marketplace saved-search alerts.

Both are one-time, ~10-minute manual setups and are documented rather than
automated because there's no free/reliable API for either.
