"""A provider that reads normalized JSON files from a folder.

Used by tests and for a dry run of the whole pipeline (alerts included)
before the real BookMyShow adapter is finished. Edit the files between
cycles to simulate shows appearing or seats freeing up.

Layout:
    <dir>/shows.json         list of Show dicts
    <dir>/seats/<show_id>.json   SeatMap dict
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..models import SeatMap, Show


class FakeProvider:
    name = "bookmyshow"  # pretends to be BMS so watches don't need changing

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)

    def shows_for_movie(self, city: str, movie: str, day: date) -> list[Show]:
        path = self.folder / "shows.json"
        if not path.exists():
            return []
        shows = [Show.from_dict(d) for d in json.loads(path.read_text())]
        return [s for s in shows if s.show_date == day]

    def seat_map(self, show: Show) -> SeatMap:
        path = self.folder / "seats" / f"{show.show_id}.json"
        if not path.exists():
            return SeatMap(show_id=show.show_id)
        return SeatMap.from_dict(json.loads(path.read_text()))

    def close(self) -> None:
        pass
