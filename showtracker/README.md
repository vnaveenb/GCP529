# ShowTracker

Personal alerts for BookMyShow (District later). It sends you a Telegram
message when:

- **bookings open** for a movie on a date,
- **a new show is added** (optionally only on a particular theatre/screen/format),
- a **sold-out show becomes bookable** again,
- **your exact seats** (e.g. H12+H13) are free, on any show of that screen in your date range,
- **seats free up**, filtered by row / category / price / "N seats together".

It checks every ~5 minutes and only alerts. You book yourself.
Design and roadmap: [PLAN.md](PLAN.md).

> **Status:** the tracker, change detection, alerts, storage and Docker setup
> are done and tested against fake data. The **BookMyShow adapter isn't
> finished**: its data feeds still need mapping from a home connection (see
> *Recon* below). Until then, `run` without `--fake` stops with a clear error.

## Must run from home

BookMyShow's Cloudflare blocks cloud/datacenter IPs (tested: 403 even with a
real browser). Run it on your **NAS VM** or any machine on your home connection.

## 1. Telegram bot (5 minutes)

1. In Telegram, message **@BotFather** → `/newbot` → pick a name → copy the **token**.
2. Open your new bot and send it any message (e.g. "hi").
3. Get your chat id: open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy
   `"chat":{"id": ...}`.
4. `cp .env.example .env` and fill in `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## 2. Configure

```bash
cp config.example.yaml config.yaml   # then edit the watches
```

Format names are matched loosely: `IMAX`, `PXL`/`P[XL]`, `BIGPIX`/`Big Pix`,
`4DX`, `DOLBY`, `EPIQ`, `ICE`, `ONYX`, `SCREENX`, `2D`, `3D`. The format is
also looked for in the screen name ("AUDI 1 - IMAX").

## 3. Run on the NAS VM (Docker)

```bash
git clone -b ccr-92f6ef6f-ffgomd https://github.com/vnaveenb/GCP529.git
cd GCP529/showtracker
cp .env.example .env && cp config.example.yaml config.yaml   # edit both
mkdir -p data
docker compose run --rm showtracker test-notify    # should ping your phone
docker compose run --rm showtracker check-config
docker compose up -d                               # runs forever, restarts on reboot
docker compose logs -f
```

Without Docker:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[browser,dev]" && playwright install --with-deps chromium
set -a; . ./.env; set +a
showtracker test-notify
showtracker run
```

## Try it without BookMyShow (fake data)

```bash
showtracker once --fake path/to/folder   # folder has shows.json and seats/<show_id>.json
```

Edit the JSON between runs to simulate a show appearing or seats freeing up.
`tests/test_tracker.py` shows the format.

## Recon: mapping BookMyShow's data feeds (one-off, needed to finish the adapter)

On a home machine **with a screen** (your laptop on the home Wi-Fi is fine):

```bash
pip install playwright && playwright install chromium
python tools/recon_bms.py
```

A browser opens. **Don't log in.** Follow the steps printed at the top of
`tools/recon_bms.py`: Chennai → a movie → Book tickets → change dates and
formats → open two seat maps → a "coming soon" movie. Close the window. The
JSON lands in `recon_out/`. Commit it to this branch (or zip it and share it).
Cookies and headers are not saved, but have a quick look first. Then the
adapter parsing gets written against those files.

## Tests

```bash
pip install -e ".[dev]" && pytest
```
