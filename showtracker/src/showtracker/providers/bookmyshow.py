"""BookMyShow adapter.

STATUS: skeleton. The session handling (a real browser, so Cloudflare lets us
in) is done. The endpoint URLs and the JSON parsing are filled in after the
recon step (tools/recon_bms.py), from fixtures captured on a home connection.
Until then shows_for_movie / seat_map raise NotImplementedError.

Why a browser and not plain HTTP: BMS sits behind Cloudflare, which blocks
datacenter IPs outright and challenges scripted clients. We open one real
Chromium page on in.bookmyshow.com and run fetch() *inside* it, so requests
carry the same cookies and fingerprint as the site's own JavaScript.
"""

from __future__ import annotations

import json
import logging
from datetime import date

from ..models import SeatMap, Show
from .base import ProviderBlocked

log = logging.getLogger(__name__)

BASE = "https://in.bookmyshow.com"

# Filled in from recon. Kept here so the whole adapter is in one place.
ENDPOINTS = {
    "showtimes": None,  # shows for (event code, region, date)
    "seat_layout": None,  # seat states for one show
    "search": None,  # movie name -> event code (optional; can use ET codes in config)
}


class BookMyShow:
    name = "bookmyshow"

    def __init__(self, headless: bool = True):
        self.headless = headless
        self._pw = self._browser = self._page = None

    # ------------------------------------------------------------ session

    def _ensure_page(self, city: str):
        if self._page is not None:
            return self._page
        from playwright.sync_api import sync_playwright  # imported lazily: optional dependency

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        ctx = self._browser.new_context(locale="en-IN", timezone_id="Asia/Kolkata")
        self._page = ctx.new_page()
        resp = self._page.goto(f"{BASE}/explore/home/{city}", wait_until="domcontentloaded", timeout=45000)
        self._check_blocked(resp.status if resp else 0, self._page.title())
        return self._page

    @staticmethod
    def _check_blocked(status: int, title: str = "") -> None:
        if status in (403, 429, 503) or "attention required" in title.lower() or "just a moment" in title.lower():
            raise ProviderBlocked(f"HTTP {status} {title!r}")

    def _get_json(self, city: str, url: str) -> dict:
        page = self._ensure_page(city)
        res = page.evaluate(
            """async (url) => {
                const r = await fetch(url, {credentials: 'include', headers: {'accept': 'application/json'}});
                return {status: r.status, text: await r.text()};
            }""",
            url,
        )
        self._check_blocked(res["status"])
        if res["status"] != 200:
            raise RuntimeError(f"BMS {res['status']} for {url}: {res['text'][:200]}")
        return json.loads(res["text"])

    # ------------------------------------------------------------ Provider API

    def shows_for_movie(self, city: str, movie: str, day: date) -> list[Show]:
        if not ENDPOINTS["showtimes"]:
            raise NotImplementedError(
                "BookMyShow showtimes endpoint not mapped yet: run tools/recon_bms.py at home "
                "and commit the fixtures (see README, 'Recon')."
            )
        raise NotImplementedError

    def seat_map(self, show: Show) -> SeatMap:
        if not ENDPOINTS["seat_layout"]:
            raise NotImplementedError("BookMyShow seat-layout endpoint not mapped yet (see README, 'Recon').")
        raise NotImplementedError

    def close(self) -> None:
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._pw = self._browser = self._page = None
