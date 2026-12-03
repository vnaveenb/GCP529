# ShowTracker — BookMyShow (and later District) availability alerts

Personal tool: watch movies/shows/theatres and get an alert the moment
something you care about changes, such as bookings opening, new shows being
added, or sold-out or blocked seats becoming available again.

Status: **planning**. Nothing is built yet. Open questions are at the bottom.

---

## 1. What we're detecting

| # | Alert | Example | How it's detected | Cost per check |
|---|-------|---------|-------------------|----------------|
| A | **Bookings opened** | "Movie X is now bookable in Hyderabad" | Movie/event page shows a *Book tickets* state or showtimes appear for a date | Low |
| B | **New shows added** | "PVR Nexus added a 10:30 PM IMAX show on 12 Dec" | Diff the list of showtimes per (movie, venue, date) | Low |
| C | **Show availability changed** | "7:00 PM show went SOLD OUT → AVAILABLE" | Showtime list carries a status per show (available / filling fast / sold out) | Low |
| D | **Seats unblocked / freed** | "2 adjacent RECLINER seats in rows J–L just opened" | Fetch the **seat layout** for a specific show and diff seat states | Higher: one request per watched show |

A to C come from the showtimes listing. D needs the per-show seat map. That's
the "theatre unblocked seats / someone cancelled" case, and it's the reason
most people build these trackers.

## 2. Recon findings (3 Dec 2026, from this cloud container)

| Site | Plain HTTP | Headless Chromium |
|------|-----------|-------------------|
| `in.bookmyshow.com` | **403 (Cloudflare)** | **403 "Attention Required! \| Cloudflare"** |
| `www.district.in` | 200 | 200 |

**Implication:** BookMyShow blocks datacenter/cloud IPs outright (likely
including GCP Cloud Run, Cloud Functions and VMs). The BMS poller must run
from a **residential IP**:

- an always-on home PC or mini-PC, **or**
- a Raspberry Pi, **or**
- an old Android phone running Termux, **or**
- a cloud runner behind a paid residential proxy (works, but costs money and is fragile).

District doesn't have this problem today, so it could run anywhere, including GCP.

## 3. Ground rules / risks

- **No public API.** BMS and District have no official API for this. We'd
  use the same internal JSON endpoints their own website/app calls, found
  with browser DevTools. These are undocumented and can change without notice.
- **Terms of Service.** Automated access is against both sites' ToS. Keep it
  personal, low-volume and polite: a handful of watches, polling every few
  minutes with jitter, no hammering and no resale. Risk if we overdo it: IP
  or account soft-blocks.
- **Alert only, no auto-booking.** The tool alerts with a deep link and you
  book manually. Auto-booking means logged-in sessions, payments and OTPs,
  which is a much bigger risk and out of scope unless you want it later.

## 4. Architecture

```
            ┌─────────────── config.yaml / bot commands ───────────────┐
            │  watches: movie / venue / date / format / seat filters   │
            └──────────────────────────────────────────────────────────┘
                                     │
   ┌───────────────┐      ┌──────────▼──────────┐      ┌────────────────┐
   │  Scheduler     │────▶│  Provider adapters   │────▶│   Normalizer     │
   │ (loop + jitter │      │  - BookMyShowAdapter │      │  Show, Venue,    │
   │  per watch)    │      │  - DistrictAdapter   │      │  SeatMap models  │
   └───────────────┘      └─────────────────────┘      └────────┬───────┘
                                                                  │
                              ┌───────────────────┐     ┌────────▼───────┐
                              │  Notifier          │◀────│  Diff engine    │
                              │  Telegram (default) │     │  prev vs now →  │
                              │  ntfy / email       │     │  events (A–D)   │
                              └───────────────────┘     └────────┬───────┘
                                                                  │
                                                         ┌────────▼───────┐
                                                         │  SQLite state   │
                                                         │  snapshots +    │
                                                         │  sent-alert log │
                                                         └────────────────┘
```

**Stack:**
- **Python 3.12**: `httpx` for JSON endpoints, with **Playwright** as a
  fallback when cookies or a Cloudflare clearance are needed.
- **SQLite** for state: last snapshot per watch and a log of sent alerts
  (dedupe, so you don't get the same alert 50 times).
- **Telegram bot** for notifications. It's free, instant, works on your phone,
  and later lets you add or remove watches by chat (`/watch`, `/list`, `/stop`).
- **Docker** image, so the same thing runs on a home PC, a Pi, or a cloud VM
  (for District).

**Provider adapter interface** (makes adding District a drop-in):

```python
class Provider(Protocol):
    def search_event(self, query: str, city: str) -> list[Event]: ...
    def showtimes(self, event_id: str, city: str, date: date) -> list[Show]: ...
    def seat_map(self, show: Show) -> SeatMap: ...          # for alert D
    def booking_url(self, show: Show) -> str: ...
```

**Polling strategy:**
- A/B/C: every 3–5 min with ±30% jitter. Back off to 15 min when nothing is
  "hot".
- D: only for explicitly watched shows. Every 1–2 min while it's close to
  showtime, and the watch stops automatically after the show starts.
- On 403/429: exponential back-off plus a "tracker is blocked" alert to you.

## 5. Phased plan

| Phase | Deliverable | Done when |
|-------|-------------|-----------|
| **0. Recon spike** (~1 session, needs your home machine) | From a residential IP, capture the BMS calls in DevTools: city/region codes, event search, showtimes-by-event, seat-layout. Save sample JSON fixtures. Check whether plain `httpx` works or Playwright is needed. | We can fetch showtimes and one seat map from a script |
| **1. MVP: alerts A + B + C** | CLI and `config.yaml` watches, SQLite state, diff engine, Telegram alerts with a booking link, Dockerfile | You get a Telegram ping when a show you watch is added or flips from sold out to available |
| **2. Seat-level alerts (D)** | Seat-map diffing with filters: category (Recliner/Gold…), min N adjacent seats, preferred rows, max price | You get "2 adjacent recliners freed in row K" |
| **3. Bot control + polish** | `/watch`, `/list`, `/stop`, `/snooze` via Telegram; health heartbeat; auto-expire past shows | No more editing YAML by hand |
| **4. District adapter** | `DistrictAdapter` using the same interface; can run on GCP | Same alerts for District |
| **5. (Optional)** | Small web dashboard, multi-city, event (non-movie) support | – |

Tests: adapters are tested against the saved JSON fixtures (no live calls in
CI). The diff engine is pure functions and fully unit-tested.

## 6. Proposed repo layout

```
showtracker/
  PLAN.md
  pyproject.toml
  Dockerfile
  config.example.yaml
  src/showtracker/
    models.py          # Event, Venue, Show, SeatMap, Seat
    providers/
      base.py
      bookmyshow.py
      district.py
    diff.py            # snapshot diff → AlertEvents
    store.py           # SQLite
    notify/telegram.py
    scheduler.py
    cli.py
  tests/
    fixtures/bms/*.json
    test_diff.py
    test_bms_parse.py
```

Example `config.yaml`:

```yaml
city: hyderabad
notify:
  telegram_chat_id: "<your chat id>"
watches:
  - name: "Movie X opening day IMAX"
    provider: bookmyshow
    movie: "Movie X"
    dates: [2026-12-18, 2026-12-19]
    venues: ["PVR Nexus", "AMB Cinemas"]   # empty = any venue in city
    formats: ["IMAX 2D"]
    alerts: [bookings_open, new_show, availability]
  - name: "Recliners for Sat night"
    provider: bookmyshow
    show_url: "https://in.bookmyshow.com/…"   # a specific show
    alerts: [seats]
    seats: { category: RECLINER, min_adjacent: 2 }
```

## 7. Open questions (need your answers)

See the chat. Answers will be recorded here.
