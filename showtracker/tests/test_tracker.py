"""End to end: fake provider -> tracker -> store -> notifier."""

import json
from datetime import datetime

from helpers import ListNotifier, seatmap, show
from showtracker.config import Config, Watch
from showtracker.models import ShowStatus
from showtracker.providers.fake import FakeProvider
from showtracker.store import Store
from showtracker.tracker import Tracker

NOW = datetime(2026, 12, 15, 12, 0)


def write(folder, shows, seats=None):
    (folder / "shows.json").write_text(json.dumps([s.to_dict() for s in shows]))
    (folder / "seats").mkdir(exist_ok=True)
    for sid, m in (seats or {}).items():
        (folder / "seats" / f"{sid}.json").write_text(json.dumps(m.to_dict()))


def make(tmp_path, watches):
    cfg = Config(city="chennai", watches=[Watch.from_dict(w) for w in watches], days_ahead=7)
    n = ListNotifier()
    t = Tracker(cfg, {"bookmyshow": FakeProvider(tmp_path)}, Store(tmp_path / "db.sqlite"), n, now=lambda: NOW)
    return t, n


def test_full_flow(tmp_path):
    t, n = make(tmp_path, [
        {"name": "Coolie IMAX", "movie": "Coolie", "formats": ["IMAX"],
         "alerts": ["bookings_open", "new_show", "availability", "specific_seats"],
         "seats": {"exact": ["H12", "H13"]}},
    ])

    # 1. Nothing listed yet -> "now watching" summary only
    write(tmp_path, [])
    t.run_once()
    assert len(n.messages) == 1 and "No matching shows" in n.messages[0]

    # 2. Bookings open; an IMAX show and a 2D show (2D filtered out). Seats taken.
    write(tmp_path,
          [show("S1", start="2026-12-18T19:00"), show("S2", fmt="2D", start="2026-12-18T20:00")],
          {"S1": seatmap("S1", sold=["H12", "H13"])})
    sent = t.run_once()
    assert [a.kind for a in sent] == ["bookings_open"]

    # 3. Show sells out, then H12+H13 free up (someone cancelled)
    write(tmp_path, [show("S1", start="2026-12-18T19:00", status=ShowStatus.SOLD_OUT)],
          {"S1": seatmap("S1", sold=["H12", "H13"])})
    assert t.run_once() == []
    write(tmp_path, [show("S1", start="2026-12-18T19:00", status=ShowStatus.ALMOST_FULL)],
          {"S1": seatmap("S1", available=["H12", "H13"])})
    sent = t.run_once()
    assert sorted(a.kind for a in sent) == ["availability", "specific_seats"]

    # 4. Same state again -> no duplicate alerts
    assert t.run_once() == []


def test_past_shows_ignored(tmp_path):
    t, n = make(tmp_path, [{"name": "w", "movie": "Coolie"}])
    write(tmp_path, [])
    t.run_once()
    write(tmp_path, [show("S1", start="2026-12-15T10:00")])  # earlier today, already started
    assert t.run_once() == []
