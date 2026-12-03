"""Decide whether a show belongs to a watch."""

from __future__ import annotations

import re

from .config import Watch
from .models import Show

# Premium formats are written many ways ("P[XL]", "PXL", "Big Pix", "BIGPIX").
# Map every spelling to a canonical tag. The format can appear in the show's
# format field *or* in the screen name ("AUDI 1 - IMAX"), so both are checked.
FORMAT_ALIASES: dict[str, list[str]] = {
    "IMAX": ["imax"],
    "PXL": ["pxl", "p[xl]", "p xl", "p-xl"],
    "BIGPIX": ["bigpix", "big pix", "big-pix"],
    "4DX": ["4dx"],
    "SCREENX": ["screenx", "screen x"],
    "DOLBY": ["dolby cinema", "dolby atmos", "dolby"],
    "EPIQ": ["epiq"],
    "ICE": ["ice"],
    "ONYX": ["onyx"],
    "MX4D": ["mx4d"],
    "3D": ["3d"],
    "2D": ["2d"],
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\[\] ]+", " ", s.lower()).strip()


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def format_tags(text: str) -> set[str]:
    """Canonical format tags found in free text."""
    low = " " + _norm(text) + " "
    squashed = _squash(text)
    tags = set()
    for tag, aliases in FORMAT_ALIASES.items():
        for a in aliases:
            a_norm = _norm(a)
            # Word-ish match for short aliases (avoid 'ice' in 'price'),
            # squashed match for spellings with brackets/spaces.
            if re.search(rf"(?<![a-z0-9]){re.escape(a_norm)}(?![a-z0-9])", low) or (
                len(_squash(a)) >= 4 and _squash(a) in squashed
            ):
                tags.add(tag)
                break
    return tags


def movie_matches(watch: Watch, show: Show) -> bool:
    want = watch.movie.strip()
    if want.upper().startswith("ET") and want[2:].isdigit():  # BMS event code
        return show.movie_id.upper() == want.upper()
    return _squash(want) in _squash(show.movie_name)


def _any_contains(needles: list[str], hay: str) -> bool:
    hay_s = _squash(hay)
    return any(_squash(n) and _squash(n) in hay_s for n in needles)


def show_matches(watch: Watch, show: Show) -> bool:
    if not watch.enabled or show.provider != watch.provider:
        return False
    if not movie_matches(watch, show):
        return False
    if watch.venues and not _any_contains(watch.venues, show.venue_name):
        return False
    if watch.screens and not _any_contains(watch.screens, show.screen_name):
        return False
    if watch.formats:
        wanted = set().union(*(format_tags(f) or {_squash(f).upper()} for f in watch.formats))
        have = format_tags(show.format) | format_tags(show.screen_name)
        # Ignore plain 2D/3D when a premium format was asked for, so "IMAX"
        # matches "IMAX 3D" but "3D" alone does not match "IMAX 2D".
        premium = wanted - {"2D", "3D"}
        if premium and not (premium & have):
            return False
        dims = wanted & {"2D", "3D"}
        if dims and not (dims & have):
            return False
    if watch.languages and not _any_contains(watch.languages, show.language):
        return False
    if watch.dates and show.show_date not in watch.dates:
        return False
    return True
