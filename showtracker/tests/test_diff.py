from helpers import seatmap, show, watch
from showtracker.diff import diff_seats, diff_shows
from showtracker.models import ShowStatus


def kinds(alerts):
    return [a.kind for a in alerts]


# ------------------------------------------------------------ shows

def test_first_run_is_silent():
    assert diff_shows(watch(), None, {"S1": show()}) == []


def test_bookings_open_then_new_show():
    w = watch()
    a = diff_shows(w, {}, {"S1": show(), "S2": show("S2", start="2026-12-18T22:00")})
    assert kinds(a) == ["bookings_open"]  # one alert per date, not per show
    assert "2 shows" in a[0].title

    prev = {"S1": show(), "S2": show("S2", start="2026-12-18T22:00")}
    cur = dict(prev, S3=show("S3", start="2026-12-18T23:30"))
    assert kinds(diff_shows(w, prev, cur)) == ["new_show"]


def test_bookings_open_for_a_new_date():
    w = watch()
    prev = {"S1": show()}
    cur = {"S1": show(), "S9": show("S9", start="2026-12-19T10:00")}
    assert kinds(diff_shows(w, prev, cur)) == ["bookings_open"]


def test_sold_out_back_to_available():
    w = watch()
    prev = {"S1": show(status=ShowStatus.SOLD_OUT)}
    cur = {"S1": show(status=ShowStatus.ALMOST_FULL)}
    assert kinds(diff_shows(w, prev, cur)) == ["availability"]
    # filling fast -> available is not interesting
    prev = {"S1": show(status=ShowStatus.FILLING_FAST)}
    assert diff_shows(w, prev, {"S1": show()}) == []


def test_alert_kinds_can_be_turned_off():
    w = watch(alerts=["availability"])
    assert diff_shows(w, {}, {"S1": show()}) == []


# ------------------------------------------------------------ exact seats

def test_exact_all_seats_freed():
    w = watch(alerts=["specific_seats"], seats={"exact": ["H12", "H13"]})
    s = show()
    old = seatmap(available=["H12"], sold=["H13"])
    new = seatmap(available=["H12", "H13"])
    a = diff_seats(w, s, old, new)
    assert kinds(a) == ["specific_seats"]
    assert "H12, H13" in a[0].title
    # no repeat while they stay free
    assert diff_seats(w, s, new, new) == []
    # only one of two free -> nothing for match=all
    assert diff_seats(w, s, seatmap(sold=["H12", "H13"]), old) == []


def test_exact_any():
    w = watch(alerts=["specific_seats"], seats={"exact": ["H12", "H13"], "match": "any"})
    a = diff_seats(w, show(), seatmap(sold=["H12", "H13"]), seatmap(available=["H13"], sold=["H12"]))
    assert "H13" in a[0].title and "H12" not in a[0].title


def test_exact_seats_on_newly_released_show():
    """Favourite seats: a brand-new show where your seats are free alerts right away."""
    w = watch(alerts=["specific_seats"], seats={"exact": ["h12", "H-13"]})
    a = diff_seats(w, show(), None, seatmap(available=["H12", "H13"]))
    assert kinds(a) == ["specific_seats"] and "available" in a[0].title


# ------------------------------------------------------------ general / fallback seats

def test_adjacent_block_freed_in_preferred_rows():
    w = watch(alerts=["seats"], seats={"min_adjacent": 2, "rows": ["G", "H"]})
    old = seatmap(available=["H5"], sold=["H6", "H7", "A1", "A2"])
    new = seatmap(available=["H5", "H6", "A1", "A2"], sold=["H7"])
    a = diff_seats(w, show(), old, new)
    assert kinds(a) == ["seats"] and "H5–H6" in a[0].body  # row A ignored


def test_single_seats_not_adjacent_no_alert():
    w = watch(alerts=["seats"], seats={"min_adjacent": 2})
    old = seatmap(sold=["H5", "H6", "H7"])
    new = seatmap(available=["H5", "H7"], sold=["H6"])
    assert diff_seats(w, show(), old, new) == []


def test_general_seats_silent_on_first_look():
    w = watch(alerts=["seats"], seats={"categories": ["RECLINER"]})
    assert diff_seats(w, show(), None, seatmap(available=["A1"], cats={"A": "RECLINER"})) == []


def test_category_filter():
    w = watch(alerts=["seats"], seats={"category": "RECLINER"})
    cats = {"A": "RECLINER", "H": "ELITE"}
    old = seatmap(sold=["A1", "H1"], cats=cats)
    new = seatmap(available=["A1", "H1"], cats=cats)
    a = diff_seats(w, show(), old, new)
    assert "A1" in a[0].body and "H1" not in a[0].body


def test_fallback_when_exact_not_free():
    w = watch(alerts=["specific_seats"], seats={"exact": ["H12", "H13"], "min_adjacent": 2, "rows": ["G"]})
    old = seatmap(sold=["H12", "H13", "G1", "G2"])
    new = seatmap(available=["G1", "G2"], sold=["H12", "H13"])
    assert kinds(diff_seats(w, show(), old, new)) == ["seats"]
