# Marketplace saved-search alerts (manual setup, not automated)

`scanner.py` only checks eBay once a day (whenever you schedule it - see
SCHEDULING.md). A genuinely underpriced listing can get posted and sold
within minutes, long before your next scheduled run. Saved-search alerts
close that gap by having the marketplace itself notify you in near
real-time. This is a one-time manual setup per search term.

## eBay saved-search alerts

eBay already has a native "notify me" feature for searches, so use it as a
supplement to the daily scan.

1. Log into eBay.com (use the account tied to your buying activity, not
   the Developer account used for the API).
2. Run a search matching one of your `ebay_search_query` values from
   `watchlist.json` (e.g. "Charizard VMAX Rainbow Rare Champion's Path").
3. Apply the same filters your watchlist item cares about (Buy It Now vs.
   Auction, condition, price range, etc.) so alerts stay relevant.
4. Click **"Save this search"** (usually near the top of the results, or
   under the search bar's bell icon).
5. In your saved searches list (Account -> Saved Searches), toggle
   **"Email me when new items match"** on for each one.
6. Repeat for each high-priority watchlist item. eBay allows a decent
   number of saved searches per account, but if you hit the limit,
   prioritize your highest-margin / highest-value items.

Tip: keep the saved-search query slightly broader than your exact
`ebay_search_query` (e.g. drop a card number) so you don't miss
mislabeled/misspelled listings that a strict query would filter out -
scanner.py's automated matching can afford to be exact, but your manual
alerts benefit from catching more edge cases since you're the one deciding
what's worth acting on.

## Facebook Marketplace saved-search alerts

Facebook Marketplace has no public API at all, so this is 100% manual -
there's no way to fold this into scanner.py.

1. Open the Facebook app (saved-search notifications are more reliable on
   mobile than desktop).
2. Go to **Marketplace** and search for the item (e.g. "Pokemon booster
   box sealed").
3. Apply a location radius and price filter that make sense for local
   pickup deals.
4. Tap the **"Alert"** / **filter/bell icon** on the search results page
   and turn on notifications for that search.
5. Facebook will now push a notification whenever a new matching listing
   is posted.
6. Repeat for each product line you want local-pickup coverage on. Sealed
   product and bulk/lot listings tend to show up here more than singles,
   since Marketplace skews toward local, cash-in-hand deals.

## Why these stay manual

- Facebook has no public marketplace API - scraping it violates their ToS
  and breaks constantly, so it's not something flip-scanner should attempt.
- eBay's Browse API (used by `ebay_client.py`) is a *pull* model - you ask
  it for listings, it doesn't push new ones to you in real-time. eBay's
  own saved-search email feature is effectively their *push* channel, and
  reusing it costs nothing extra.
- Together, the daily automated scan + these two manual alert channels
  give you both broad daily coverage and fast reaction time on the
  best deals.
