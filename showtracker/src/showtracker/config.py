"""Load and validate config.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import yaml

from .models import parse_seat_id

ALERT_KINDS = {
    "bookings_open",  # first shows appear for a movie on a date
    "new_show",  # an extra show is added
    "availability",  # sold out / almost full -> bookable again
    "seats",  # seats freed (category / adjacency / rows filter)
    "specific_seats",  # exact seats like H12 H13 are free
}


@dataclass
class SeatFilter:
    exact: list[str] = field(default_factory=list)  # ["H12", "H13"]
    match: str = "all"  # "all" | "any"
    min_adjacent: int = 0  # 0 = not used
    rows: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    max_price: float | None = None

    @classmethod
    def from_dict(cls, d: dict | None) -> "SeatFilter":
        d = d or {}
        exact = [
            "".join(map(str, parse_seat_id(s))) for s in d.get("exact", [])
        ]
        match = d.get("match", "all")
        if match not in ("all", "any"):
            raise ValueError(f"seats.match must be 'all' or 'any', got {match!r}")
        cats = d.get("category", d.get("categories", []))
        if isinstance(cats, str):
            cats = [cats]
        return cls(
            exact=exact,
            match=match,
            min_adjacent=int(d.get("min_adjacent", 0)),
            rows=[r.upper() for r in d.get("rows", [])],
            categories=[c.upper() for c in cats],
            max_price=d.get("max_price"),
        )

    @property
    def has_fallback(self) -> bool:
        return self.min_adjacent > 0 or bool(self.rows) or bool(self.categories)


@dataclass
class Watch:
    name: str
    provider: str = "bookmyshow"
    movie: str = ""  # name (fuzzy) or provider movie id like "ET00012345"
    venues: list[str] = field(default_factory=list)  # empty = any venue in city
    screens: list[str] = field(default_factory=list)  # aliases, empty = any screen
    formats: list[str] = field(default_factory=list)  # empty = any format
    languages: list[str] = field(default_factory=list)
    dates: list[date] = field(default_factory=list)  # explicit list of dates
    alerts: list[str] = field(default_factory=lambda: ["bookings_open", "new_show", "availability"])
    seats: SeatFilter = field(default_factory=SeatFilter)
    enabled: bool = True

    @classmethod
    def from_dict(cls, d: dict) -> "Watch":
        if "name" not in d:
            raise ValueError(f"watch is missing 'name': {d}")
        alerts = d.get("alerts", ["bookings_open", "new_show", "availability"])
        bad = set(alerts) - ALERT_KINDS
        if bad:
            raise ValueError(f"watch {d['name']!r}: unknown alerts {sorted(bad)}; valid: {sorted(ALERT_KINDS)}")
        seats = SeatFilter.from_dict(d.get("seats"))
        if "specific_seats" in alerts and not seats.exact:
            raise ValueError(f"watch {d['name']!r}: 'specific_seats' needs seats.exact, e.g. [H12, H13]")
        if not d.get("movie"):
            raise ValueError(f"watch {d['name']!r}: 'movie' is required")
        venues = d.get("venues", [d["venue"]] if d.get("venue") else [])
        return cls(
            name=d["name"],
            provider=d.get("provider", "bookmyshow"),
            movie=str(d["movie"]),
            venues=list(venues),
            screens=list(d.get("screens", [])),
            formats=list(d.get("formats", [])),
            languages=list(d.get("languages", [])),
            dates=_parse_dates(d.get("dates", [])),
            alerts=list(alerts),
            seats=seats,
            enabled=bool(d.get("enabled", True)),
        )

    @property
    def wants_seat_maps(self) -> bool:
        return "seats" in self.alerts or "specific_seats" in self.alerts


def _parse_dates(raw) -> list[date]:
    """Accepts a list of dates, or {from: .., to: ..} for a range."""
    if isinstance(raw, dict):
        start = _to_date(raw["from"])
        end = _to_date(raw["to"])
        if end < start:
            raise ValueError(f"date range ends before it starts: {raw}")
        return [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return [_to_date(x) for x in raw]


def _to_date(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


@dataclass
class Config:
    city: str
    watches: list[Watch]
    poll_minutes: float = 5.0
    jitter: float = 0.3
    days_ahead: int = 7  # used when a watch has no explicit dates
    db_path: str = "showtracker.db"
    telegram_token: str = ""
    telegram_chat_id: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        with open(path) as f:
            raw = yaml.safe_load(f) or {}
        notify = raw.get("notify", {}) or {}
        tg = notify.get("telegram", {}) or {}
        return cls(
            city=raw.get("city", "chennai").lower(),
            watches=[Watch.from_dict(w) for w in raw.get("watches", [])],
            poll_minutes=float(raw.get("poll_minutes", 5)),
            jitter=float(raw.get("jitter", 0.3)),
            days_ahead=int(raw.get("days_ahead", 7)),
            db_path=raw.get("db_path", "showtracker.db"),
            # Secrets come from the environment so the config can be committed.
            telegram_token=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", str(tg.get("chat_id", ""))),
        )
