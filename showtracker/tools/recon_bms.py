"""Capture BookMyShow's internal JSON calls while YOU browse the site.

Run this on a machine at home (BookMyShow blocks cloud IPs), ideally one with a
screen, e.g. your laptop on the same Wi-Fi as the NAS:

    pip install playwright && playwright install chromium
    python tools/recon_bms.py

A Chrome window opens. DO NOT LOG IN. Then, in that window:
  1. Pick Chennai as the city.
  2. Open a movie that is currently showing, then click "Book tickets".
  3. Change the date once or twice, and filter by a format (IMAX / P[XL]).
  4. Click a showtime, pick a seat count, and wait for the SEAT MAP to load.
  5. Do step 4 for a second show (ideally one that's nearly sold out).
  6. Also open a movie that is "coming soon" (bookings not open yet).
Then close the window. Captured JSON is saved to recon_out/.

Only response bodies, URLs, methods and POST bodies from bookmyshow.com hosts
are saved. Cookies and request headers are NOT saved. Look through
recon_out/ before sharing it anyway.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "recon_out")
HOST_RE = re.compile(r"(^|\.)bookmyshow\.com$")
SKIP_PATH = re.compile(r"\.(js|css|png|jpe?g|gif|svg|webp|woff2?|ico)(\?|$)|/(analytics|tracking|log|beacon|collect)", re.I)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    counter = {"n": 0}
    index = []

    def on_response(resp):
        try:
            u = urlparse(resp.url)
            if not HOST_RE.search(u.hostname or "") or SKIP_PATH.search(u.path):
                return
            ctype = resp.headers.get("content-type", "")
            body_bytes = resp.body()
            text = body_bytes.decode("utf-8", "replace")
            is_json = "json" in ctype or text.lstrip()[:1] in "{["
            # The seat layout has historically come back as a delimited string
            # rather than JSON, so keep text responses from API-looking paths too.
            looks_api = any(k in u.path.lower() for k in ("api", "serv", "getdata", "seat", "show", "layout"))
            if not (is_json or (looks_api and "html" not in ctype)):
                return
            counter["n"] += 1
            name = f"{counter['n']:03d}_" + re.sub(r"[^a-zA-Z0-9]+", "_", u.path).strip("_")[:80]
            try:
                body = json.loads(text)
            except ValueError:
                body = text
            req = resp.request
            rec = {
                "method": req.method,
                "url": resp.url,
                "status": resp.status,
                "content_type": ctype,
                "post_data": req.post_data,
                "page_url": resp.frame.url if resp.frame else None,
                "body": body,
            }
            (OUT / f"{name}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
            index.append(f"{counter['n']:03d} {resp.status} {req.method} {resp.url[:200]}")
            print(index[-1], flush=True)
        except Exception as e:  # never let capture crash the browser
            print("capture error:", e, file=sys.stderr)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        ctx = browser.new_context(locale="en-IN", timezone_id="Asia/Kolkata", viewport={"width": 1366, "height": 850})
        ctx.on("response", on_response)
        page = ctx.new_page()
        page.goto("https://in.bookmyshow.com/explore/home/chennai")
        print("\nBrowse as described in the script header. Close the browser window when done.\n")
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        browser.close()

    (OUT / "_index.txt").write_text("\n".join(index) + "\n")
    print(f"\nSaved {counter['n']} responses to {OUT}/  (see {OUT}/_index.txt)")


if __name__ == "__main__":
    main()
