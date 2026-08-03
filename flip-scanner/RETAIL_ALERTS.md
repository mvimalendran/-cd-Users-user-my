# Retail restock/price-drop alerts (manual setup, not automated)

flip-scanner intentionally does **not** try to scrape or poll retailer
websites (Target, Walmart, Best Buy, local game stores, etc.) for sealed
Pokémon / Dragon Ball Super restocks. There's no free, reliable, ToS-safe
API for retail inventory, and scraping retail sites tends to be brittle and
gets your IP blocked quickly. The practical free solution is
**NowInStock.net**, a community-run tracker that already does this well.

This is a one-time, ~10 minute manual setup.

## 1. Create a free NowInStock account

1. Go to NowInStock.net and sign up for a free account (this unlocks email
   alerts - anonymous browsing doesn't get notifications).
2. Confirm your email.

## 2. Find the right category pages

NowInStock organizes stock trackers by category/game. Look for:

- **Pokémon** -> their dedicated Pokémon TCG restock tracker page (covers
  Target, Walmart, Best Buy, Costco, Sam's Club, GameStop, and hobby shops
  depending on the product).
- **Dragon Ball Super Card Game** -> their trading card game / DBS section
  (coverage is thinner than Pokémon's - also keep an eye on hobby-shop-
  specific trackers since DBS restocks skew more toward LGS and Amazon).

## 3. Set up alerts per product

On each product's tracker row, there's usually a bell/notification icon or
an "Alert Me" option once you're logged in. Turn on alerts for:

- The specific SKUs you're targeting (e.g. "Pokémon 151 Booster Box",
  "Scarlet & Violet Elite Trainer Box", "Zenkai Series booster box").
- Optionally, "any restock" for a whole product line if you want broader
  coverage instead of a single SKU.

You can choose your notification method - email is the simplest and pairs
naturally with the rest of this project's email alerts. Some trackers also
offer Discord webhook integration if you'd rather get a ping there.

## 4. Re-check periodically

New products (new sets, reprints) get added to NowInStock's tracked list
over time, but not instantly. Every month or so, search the site for any
new Pokémon/DBS releases you're targeting and add alerts for those too.

## 5. What this gets you vs. flip-scanner

- **flip-scanner** (scanner.py) watches *resale marketplaces* (eBay) for
  underpriced listings relative to market value - it runs on a schedule and
  needs no manual attention once configured.
- **NowInStock alerts** watch *retail inventory* so you can buy sealed
  product at MSRP before it sells out - this is inherently a "race to
  click buy" situation and needs a human (you) to act on the email/Discord
  ping immediately. There's no way to automate the actual purchase
  reliably or safely, so this stays a manual, human-in-the-loop step.
