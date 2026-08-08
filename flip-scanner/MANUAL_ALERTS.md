# Manual alert channels (no API, not automated)

`flip-scanner` only covers eBay, and only checks it once per scheduled run
(cron - see the README's Scheduling section). Two other channels matter for
this kind of resale hunting and have **no usable public API**, so they stay
manual, human-in-the-loop steps rather than something the scanner can do
for you:

- **Facebook Marketplace** - local-pickup listings, sealed product/lots.
- **General retail restocks** (Target, Walmart, Best Buy, GameStop, LGS
  sites) - MSRP sealed product before it hits resale markets at all.

## eBay saved-search alerts (supplement to the daily scan)

A genuinely underpriced eBay listing can post and sell within minutes,
long before the next scheduled `flip-scanner` run. eBay's own "notify me"
saved-search feature closes that gap with near-real-time push alerts. This
is a one-time manual setup per search term.

1. Log into eBay.com with your buying account (not the Developer account
   used for the API keys).
2. Run a search matching one of your priority watchlist terms from
   `config/config.json` (e.g. "Destined Rivals", "Cynthia's Spiritomb",
   "Greninja Illustration Rare") or a broad category query.
3. Apply the same filters you care about (price range, Buy It Now vs.
   Auction, condition).
4. Click **"Save this search"** (near the top of results, or the bell icon).
5. Under Account -> Saved Searches, toggle **"Email me when new items
   match"** for each one.
6. Prioritize your highest-value watchlist items if you hit eBay's saved
   search limit.

Tip: keep the saved-search query slightly broader than what you'd feed the
scanner (e.g. drop a card number) so you catch mislabeled/misspelled
listings a strict automated query would miss - the scanner's fuzzy matcher
can afford to be picky, your manual alerts benefit from casting wider.

## Facebook Marketplace saved-search alerts

Facebook Marketplace has no public API, so this is 100% manual.

1. Open the Facebook app (saved-search notifications are more reliable on
   mobile than desktop).
2. Go to **Marketplace** and search for the item (e.g. "Pokemon TCG booster
   box sealed", "Dragon Ball Super booster box").
3. Apply a location radius and price filter that make sense for local
   pickup.
4. Tap the **alert/bell icon** on the results page and turn on
   notifications for that search.
5. Repeat per product line. Sealed product and bulk lots show up here more
   than singles, since Marketplace skews toward local, cash-in-hand deals.

## Retail restock / price-drop alerts - use NowInStock.net

`flip-scanner` intentionally does not scrape or poll retailer sites for
sealed restocks - there's no free, reliable, ToS-safe API for retail
inventory, and scraping retail sites is brittle and gets IPs blocked fast.
The practical free solution is **[NowInStock.net](https://nowinstock.net/)**,
a community-run tracker that already does this well.

1. Create a free NowInStock account and confirm your email (alerts require
   a logged-in account; anonymous browsing doesn't get notified).
2. Find the right category pages - NowInStock has a dedicated Pokemon TCG
   tracker (Target/Walmart/Best Buy/Costco/Sam's Club/GameStop coverage)
   and a trading-card-game section that covers Dragon Ball Super (thinner
   coverage than Pokemon - also watch hobby-shop-specific trackers).
3. On each product's tracker row, turn on alerts (bell/"Alert Me") for the
   specific SKUs you're targeting, or "any restock" for a whole product
   line.
4. Choose email (pairs naturally with `flip-scanner`'s own email alerts)
   or a Discord webhook if a tracker offers one.
5. Re-check every month or so for newly tracked SKUs as new sets/reprints
   release.

This is a "race to click buy" situation, so treat it as human-in-the-loop -
there's no safe way to automate the actual purchase.

## Why these stay manual, summarized

| Channel | Automatable? | Why |
|---|---|---|
| eBay listings | Yes - `flip-scanner` | Browse API, official, OAuth |
| eBay real-time push | No | Use eBay's own saved-search email (its push channel) |
| Facebook Marketplace | No | No public API; scraping violates ToS |
| Retail restocks | No | No public inventory API; use NowInStock.net |

Together: the scheduled `flip-scanner` run gives broad daily eBay
coverage, and these two manual channels give you fast reaction time on
resale deals and MSRP restocks.
