"""
view_hits.py

A tiny local dashboard for flip-scanner. No web framework required - it
uses Python's built-in http.server and re-reads watchlist.json /
hits_log.json on every page load, so you always see the latest data
(including any manual edits you make to hits_log.json).

Run it with:
    python view_hits.py

Then open http://localhost:8000 in your browser. Press Ctrl+C to stop.

--- Marking a deal as purchased -------------------------------------------
Open hits_log.json in any text editor and change an entry's "status" field
from "new" to "purchased" (once you've bought it) or "sold" (once you've
resold it). The dashboard uses that to compute your invested $ and
estimated profit, and to flag anything that turned into a loss.
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).parent
WATCHLIST_FILE = BASE_DIR / "watchlist.json"
HITS_LOG_FILE = BASE_DIR / "hits_log.json"

PORT = 8000

# Statuses that count as "money spent" for the invested/profit stats.
INVESTED_STATUSES = {"purchased", "sold"}


def load_json(path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r") as f:
            return json.load(f)
    except json.JSONDecodeError:
        return default


def badge_for_hit(hit):
    """Return (badge_text, css_class) for a single hits_log.json entry."""
    status = hit.get("status", "new")
    margin = hit.get("margin_pct", 0)

    if status in INVESTED_STATUSES:
        resale = hit.get("reference_resale_price", 0)
        listing_price = hit.get("listing_price", 0)
        fee_pct = 13  # matches scanner.py's default; edit here if you changed FEE_PCT
        profit = resale * (1 - fee_pct / 100) - listing_price
        if profit < 0:
            return "LOSS", "badge-loss"
        return f"{status.upper()} (+${profit:.2f})", "badge-purchased"

    if margin >= 20:
        return "HIT", "badge-hit"
    return "PASS", "badge-pass"


def compute_stats(hits_log):
    invested = 0.0
    profit = 0.0
    for hit in hits_log:
        if hit.get("status") in INVESTED_STATUSES:
            resale = hit.get("reference_resale_price", 0)
            listing_price = hit.get("listing_price", 0)
            fee_pct = 13
            invested += listing_price
            profit += resale * (1 - fee_pct / 100) - listing_price
    return invested, profit


def render_watchlist_rows(watchlist):
    rows = []
    for item in watchlist:
        price_source = "TCGPlayer (live)" if item.get("use_tcgplayer_price") else "Manual"
        manual_price = item.get("reference_resale_price")
        max_buy = item.get("max_buy_price")
        rows.append(
            f"<tr>"
            f"<td>{item['name']}</td>"
            f"<td>{item['category']}</td>"
            f"<td>{item['item_type']}</td>"
            f"<td>{price_source}</td>"
            f"<td>{'$' + format(manual_price, '.2f') if manual_price else '-'}</td>"
            f"<td>{'$' + format(max_buy, '.2f') if max_buy else '-'}</td>"
            f"</tr>"
        )
    return "\n".join(rows) if rows else "<tr><td colspan='6'>No items in watchlist.json yet.</td></tr>"


def render_hits_rows(hits_log):
    rows = []
    # Most recent first.
    for hit in sorted(hits_log, key=lambda h: h.get("timestamp", ""), reverse=True):
        badge_text, badge_class = badge_for_hit(hit)
        rows.append(
            f"<tr>"
            f"<td>{hit.get('timestamp', '')[:19].replace('T', ' ')}</td>"
            f"<td>{hit.get('name', '')}</td>"
            f"<td>{hit.get('category', '')}</td>"
            f"<td>{hit.get('platform', '')}</td>"
            f"<td>${hit.get('listing_price', 0):.2f}</td>"
            f"<td>${hit.get('reference_resale_price', 0):.2f}</td>"
            f"<td>{hit.get('margin_pct', 0):.1f}%</td>"
            f"<td><a href='{hit.get('listing_url', '#')}' target='_blank'>link</a></td>"
            f"<td>{hit.get('status', 'new')}</td>"
            f"<td><span class='badge {badge_class}'>{badge_text}</span></td>"
            f"</tr>"
        )
    return "\n".join(rows) if rows else "<tr><td colspan='10'>No hits logged yet - run scanner.py.</td></tr>"


PAGE_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>flip-scanner dashboard</title>
  <style>
    body {{ font-family: -apple-system, Arial, sans-serif; margin: 2rem; background: #f7f7f8; color: #222; }}
    h1 {{ margin-bottom: 0.25rem; }}
    h2 {{ margin-top: 2.5rem; }}
    table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #eee; font-size: 14px; }}
    th {{ background: #eee; }}
    .stats {{ display: flex; gap: 2rem; margin: 1rem 0; }}
    .stat-box {{ background: white; padding: 1rem 1.5rem; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
    .stat-box .label {{ font-size: 12px; color: #666; text-transform: uppercase; }}
    .stat-box .value {{ font-size: 22px; font-weight: bold; }}
    .badge {{ padding: 3px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; color: white; }}
    .badge-hit {{ background: #2e9e44; }}
    .badge-pass {{ background: #999; }}
    .badge-loss {{ background: #c0392b; }}
    .badge-purchased {{ background: #2980b9; }}
    .refresh-note {{ color: #666; font-size: 13px; }}
  </style>
</head>
<body>
  <h1>flip-scanner dashboard</h1>
  <p class="refresh-note">Reload this page any time to see the latest watchlist.json / hits_log.json.</p>

  <div class="stats">
    <div class="stat-box">
      <div class="label">Total Invested</div>
      <div class="value">${invested:.2f}</div>
    </div>
    <div class="stat-box">
      <div class="label">Est. Profit</div>
      <div class="value">${profit:.2f}</div>
    </div>
    <div class="stat-box">
      <div class="label">Total Hits Logged</div>
      <div class="value">{hit_count}</div>
    </div>
  </div>

  <h2>Watchlist</h2>
  <table>
    <tr><th>Name</th><th>Category</th><th>Type</th><th>Price Source</th><th>Manual Ref Price</th><th>Max Buy Price</th></tr>
    {watchlist_rows}
  </table>

  <h2>Deal Log</h2>
  <table>
    <tr>
      <th>Timestamp</th><th>Name</th><th>Category</th><th>Platform</th>
      <th>Listing Price</th><th>Resale Price</th><th>Margin</th><th>Link</th><th>Status</th><th>Result</th>
    </tr>
    {hits_rows}
  </table>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_response(404)
            self.end_headers()
            return

        watchlist = load_json(WATCHLIST_FILE, [])
        hits_log = load_json(HITS_LOG_FILE, [])
        invested, profit = compute_stats(hits_log)

        html = PAGE_TEMPLATE.format(
            invested=invested,
            profit=profit,
            hit_count=len(hits_log),
            watchlist_rows=render_watchlist_rows(watchlist),
            hits_rows=render_hits_rows(hits_log),
        )

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, format, *args):
        pass  # keep the console quiet


def main():
    server = HTTPServer(("localhost", PORT), DashboardHandler)
    print(f"flip-scanner dashboard running at http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
