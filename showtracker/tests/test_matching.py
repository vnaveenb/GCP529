from datetime import date

import pytest

from helpers import show, watch
from showtracker.matching import format_tags, show_matches


@pytest.mark.parametrize("text,tag", [
    ("IMAX 2D", "IMAX"),
    ("P[XL] 2D", "PXL"),
    ("PXL", "PXL"),
    ("Big Pix 3D", "BIGPIX"),
    ("BIGPIX", "BIGPIX"),
    ("AUDI 3 - IMAX", "IMAX"),
    ("4DX 3D", "4DX"),
])
def test_format_aliases(text, tag):
    assert tag in format_tags(text)


def test_ice_not_matched_inside_other_words():
    assert "ICE" not in format_tags("Office Price Audi")


def test_premium_format_filter():
    w = watch(formats=["IMAX", "PXL", "Big Pix"])
    assert show_matches(w, show(fmt="IMAX 3D"))
    assert show_matches(w, show(fmt="P[XL] 2D"))
    assert show_matches(w, show(fmt="2D", screen="BIG PIX"))  # format only in screen name
    assert not show_matches(w, show(fmt="2D", screen="AUDI 4"))


def test_imax_3d_only():
    w = watch(formats=["IMAX 3D"])
    assert show_matches(w, show(fmt="IMAX 3D"))
    assert not show_matches(w, show(fmt="IMAX 2D"))


def test_venue_screen_date_movie_filters():
    w = watch(venues=["Palazzo"], screens=["AUDI 1", "Screen 1"], dates=["2026-12-18"])
    assert show_matches(w, show())
    assert not show_matches(w, show(venue="AGS Villivakkam"))
    assert not show_matches(w, show(screen="AUDI 2"))
    assert not show_matches(w, show(start="2026-12-19T19:00"))
    assert not show_matches(w, show(movie="Some Other Movie"))


def test_movie_by_event_code():
    assert show_matches(watch(movie="ET00000001"), show())
    assert not show_matches(watch(movie="ET00000002"), show())


def test_date_range():
    w = watch(dates={"from": "2026-12-18", "to": "2026-12-20"})
    assert w.dates == [date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)]


def test_specific_seats_requires_exact():
    with pytest.raises(ValueError):
        watch(alerts=["specific_seats"])
