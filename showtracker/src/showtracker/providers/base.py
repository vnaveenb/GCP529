"""The interface every ticketing site adapter implements."""

from __future__ import annotations

from datetime import date
from typing import Protocol

from ..models import SeatMap, Show


class ProviderBlocked(Exception):
    """The site refused us (403 / 429 / Cloudflare challenge). Back off."""


class Provider(Protocol):
    name: str

    def shows_for_movie(self, city: str, movie: str, day: date) -> list[Show]:
        """All shows of a movie in a city on one date. `movie` is a name or a
        provider id. Returns [] if bookings for that date haven't opened."""
        ...

    def seat_map(self, show: Show) -> SeatMap:
        """Seat states for one show."""
        ...

    def close(self) -> None: ...
