"""Provider-neutral data models. Every provider adapter converts its raw JSON into these."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import Enum


class ShowStatus(str, Enum):
    AVAILABLE = "available"
    FILLING_FAST = "filling_fast"
    ALMOST_FULL = "almost_full"
    SOLD_OUT = "sold_out"
    UNKNOWN = "unknown"

    @property
    def bookable(self) -> bool:
        return self in (ShowStatus.AVAILABLE, ShowStatus.FILLING_FAST, ShowStatus.ALMOST_FULL)


class SeatState(str, Enum):
    AVAILABLE = "available"
    SOLD = "sold"
    BLOCKED = "blocked"  # held back by the theatre
    HELD = "held"  # temporarily locked by someone in checkout
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Show:
    provider: str
    show_id: str
    movie_id: str
    movie_name: str
    venue_id: str
    venue_name: str
    screen_name: str
    format: str  # e.g. "IMAX 2D", "P[XL] 2D", "4DX 3D"
    language: str
    start: datetime
    status: ShowStatus = ShowStatus.UNKNOWN
    booking_url: str = ""

    @property
    def show_date(self) -> date:
        return self.start.date()

    def to_dict(self) -> dict:
        d = asdict(self)
        d["start"] = self.start.isoformat()
        d["status"] = self.status.value
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Show":
        d = dict(d)
        d["start"] = datetime.fromisoformat(d["start"])
        d["status"] = ShowStatus(d["status"])
        return cls(**d)

    def label(self) -> str:
        return (
            f"{self.movie_name} | {self.venue_name} {self.screen_name} | "
            f"{self.format} {self.language} | {self.start:%a %d %b %I:%M %p}"
        )


_SEAT_RE = re.compile(r"^([A-Z]+)\s*-?\s*(\d+)$")


def parse_seat_id(text: str) -> tuple[str, int]:
    """'H12' / 'h 12' / 'H-12' -> ('H', 12)."""
    m = _SEAT_RE.match(text.strip().upper())
    if not m:
        raise ValueError(f"Not a seat id: {text!r} (expected something like H12)")
    return m.group(1), int(m.group(2))


@dataclass(frozen=True)
class Seat:
    row: str
    number: int
    state: SeatState
    category: str = ""  # e.g. "RECLINER", "ELITE", "PRIME"
    price: float | None = None
    # Physical position in the row (column index). Adjacency uses this, because
    # seat numbers can skip over aisles. Falls back to `number` if the provider
    # gives no column.
    col: int | None = None

    @property
    def id(self) -> str:
        return f"{self.row}{self.number}"

    @property
    def position(self) -> int:
        return self.col if self.col is not None else self.number


@dataclass
class SeatMap:
    show_id: str
    seats: dict[str, Seat] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "show_id": self.show_id,
            "seats": [
                {**asdict(s), "state": s.state.value} for s in self.seats.values()
            ],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SeatMap":
        seats = {}
        for s in d["seats"]:
            s = dict(s)
            s["state"] = SeatState(s["state"])
            seat = Seat(**s)
            seats[seat.id] = seat
        return cls(show_id=d["show_id"], seats=seats)

    def available_ids(self) -> set[str]:
        return {sid for sid, s in self.seats.items() if s.state == SeatState.AVAILABLE}
