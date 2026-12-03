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

| E | **Screen-specific show released** | "AMB Cinemas **Screen 1 (IMAX/Dolby)** just opened shows for Fri 18 Dec" | Same showtimes listing, filtered by venue **and screen/audi name** and format | Low |
| F | **Specific seat(s) free** | "**H12 + H13** at Prasads Large Screen, 7 PM Sat, are available" | Seat map for the show, check the exact seat IDs (row + number) | Higher: one request per watched show |
| G | **Favourite seats across shows** | "Your seats H12–H13 on IMAX screen are free in **any** show 18–21 Dec" | E + F combined: when a new show appears on that screen, start checking its seat map for those seats | Grows with the number of shows |

A to C and E come from the showtimes listing. D, F and G need the per-show
seat map. D covers "the theatre unblocked seats / someone cancelled", F and G
"I want *my* seats on *that* screen". Together they're why most people build
these trackers.

**Notes on seat- and screen-level watches:**
- A **screen** (audi) belongs to a venue, and each show carries its screen
  name. Screen names aren't fully consistent ("AUDI 1", "Screen 1 - IMAX"), so
  watches match on venue + a screen alias list, fixed once per theatre.
- Seat IDs (row letter + number) are stable for a given screen layout, so a
  "favourite seats" watch can be saved once per screen and reused for every show.
- Picking seats: the bot sends the seat map as an image or grid
  (`/seats <show>`) and you reply with `H12 H13`. Alternatively, paste them in config.
- Seat states we'll distinguish: available / sold / blocked (held by the
  theatre) / temporarily held (someone in checkout). "Held" seats often come
  back within ~10 min when a payment fails, so these get a lower-priority alert.
- Options per watch: `all` (alert only when every listed seat is free) or
  `any`, plus a fallback "or any N adjacent seats in rows G–J".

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
| **1b. Screen filter (E)** | Venue + screen alias matching on showtimes | You get "IMAX screen opened Friday shows" |
| **2. Seat-level alerts (D, F, G)** | Seat-map parsing and diffing; exact-seat watches (`all`/`any`); favourite seats saved per screen and applied to new shows automatically; category / adjacency / row / price filters | You get "H12+H13 free on IMAX, 7 PM Sat" |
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
  - name: "My IMAX seats, opening weekend"
    provider: bookmyshow
    movie: "Movie X"
    venue: "AMB Cinemas"
    screens: ["Screen 1", "AUDI 1", "IMAX"]   # aliases for the same screen
    dates: [2026-12-18, 2026-12-21]           # range
    alerts: [screen_show_released, specific_seats]
    seats:
      exact: [H12, H13]
      match: all                               # or: any
      fallback: { min_adjacent: 2, rows: [G, H, J] }
```

## 7. Decisions (3 Dec 2026)

| Question | Answer |
|----------|--------|
| Where it runs | **VM on the home NAS** (residential IP, so the Cloudflare block doesn't apply) |
| City | **Chennai** |
| Formats | All, with focus on **IMAX, Big Pix, P[XL]** |
| Alerts wanted | **Both** bookings-open/new-show **and** freed/specific seats |
| Channel | Easiest to build: **Telegram** |
| Interval | **5 min** is fine |
| Scope | **Movies only**, **alerts only** (you book yourself) |
| Location of code | `showtracker/` folder in GCP529, branch `ccr-92f6ef6f-ffgomd`; to be moved to its own repo later |
| Fallback seats | Default chosen: optional per watch (`min_adjacent` / `rows`), fires only when seats **free up**, never on top of an exact-seat alert in the same check |

## 8. Progress

- [x] Models, config, format/screen matching (IMAX / P[XL] / Big Pix aliases)
- [x] Diff engine: bookings open, new show, sold-out → available, exact seats (all/any), favourite seats on new shows, adjacent-block fallback
- [x] SQLite state + 30-min dedupe cooldown; Telegram notifier; console fallback
- [x] Tracker loop with jitter, back-off and a "being blocked" alert
- [x] Fake provider + end-to-end tests; Dockerfile + compose for the NAS
- [ ] **Recon** on a home connection (`tools/recon_bms.py`) → fixtures
- [ ] BookMyShow adapter: showtimes + seat layout parsing against fixtures
- [ ] First live run on the NAS
- [ ] Telegram commands (`/watch`, `/list`, `/stop`, `/seats`)
- [ ] District adapter
