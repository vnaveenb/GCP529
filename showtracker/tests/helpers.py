from datetime import datetime

from showtracker.config import Watch
from showtracker.models import Seat, SeatMap, SeatState, Show, ShowStatus


def show(sid="S1", movie="Coolie", venue="PVR Palazzo, Vadapalani", screen="AUDI 1",
         fmt="IMAX 2D", start="2026-12-18T19:00", status=ShowStatus.AVAILABLE, lang="Tamil"):
    return Show(
        provider="bookmyshow", show_id=sid, movie_id="ET00000001", movie_name=movie,
        venue_id="V1", venue_name=venue, screen_name=screen, format=fmt, language=lang,
        start=datetime.fromisoformat(start), status=status, booking_url=f"https://example/{sid}",
    )


def watch(**kw):
    d = {"name": "w", "movie": "Coolie"}
    d.update(kw)
    return Watch.from_dict(d)


def seatmap(sid="S1", available=(), sold=(), cats=None):
    """available/sold: iterables of seat ids like 'H12'."""
    from showtracker.models import parse_seat_id

    seats = {}
    for ids, state in ((available, SeatState.AVAILABLE), (sold, SeatState.SOLD)):
        for i in ids:
            row, n = parse_seat_id(i)
            seats[i] = Seat(row=row, number=n, state=state, category=(cats or {}).get(row, "ELITE"))
    return SeatMap(show_id=sid, seats=seats)


class ListNotifier:
    def __init__(self):
        self.messages = []

    def send(self, text):
        self.messages.append(text)
