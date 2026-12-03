"""Compare the previous snapshot with the current one and produce alerts.

Pure functions: no network, no database, which keeps them easy to test.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .config import SeatFilter, Watch
from .models import Seat, SeatMap, SeatState, Show, ShowStatus

MAX_SEATS_LISTED = 12


@dataclass(frozen=True)
class Alert:
    kind: str
    watch: str
    title: str
    body: str
    url: str = ""
    key: str = ""  # dedupe key

    def text(self) -> str:
        parts = [self.title, self.body]
        if self.url:
            parts.append(self.url)
        return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------- shows


def diff_shows(
    watch: Watch,
    prev: dict[str, Show] | None,
    cur: dict[str, Show],
) -> list[Alert]:
    """prev is None the first time a watch is checked: no alerts then, because
    everything would look 'new'. The caller sends a one-off summary instead."""
    if prev is None:
        return []
    alerts: list[Alert] = []

    prev_dates = defaultdict(list)
    for s in prev.values():
        prev_dates[s.show_date].append(s)
    cur_dates: dict[date, list[Show]] = defaultdict(list)
    for s in cur.values():
        cur_dates[s.show_date].append(s)

    opened_dates = set()
    if "bookings_open" in watch.alerts:
        for d, shows in sorted(cur_dates.items()):
            if not prev_dates.get(d):
                opened_dates.add(d)
                alerts.append(_bookings_open_alert(watch, d, shows))

    if "new_show" in watch.alerts:
        for sid, s in sorted(cur.items(), key=lambda kv: kv[1].start):
            if sid not in prev and s.show_date not in opened_dates:
                alerts.append(
                    Alert(
                        kind="new_show",
                        watch=watch.name,
                        title=f"🆕 New show added — {s.movie_name}",
                        body=_show_line(s),
                        url=s.booking_url,
                        key=f"new_show:{s.provider}:{sid}",
                    )
                )

    if "availability" in watch.alerts:
        for sid, s in cur.items():
            old = prev.get(sid)
            if old and old.status == ShowStatus.SOLD_OUT and s.status.bookable:
                alerts.append(
                    Alert(
                        kind="availability",
                        watch=watch.name,
                        title=f"🎟️ Back in stock — {s.movie_name}",
                        body=f"{_show_line(s)}\nWas SOLD OUT, now {s.status.value.replace('_', ' ').upper()}",
                        url=s.booking_url,
                        key=f"availability:{s.provider}:{sid}:{s.status.value}",
                    )
                )
    return alerts


def _bookings_open_alert(watch: Watch, d: date, shows: list[Show]) -> Alert:
    shows = sorted(shows, key=lambda s: (s.venue_name, s.start))
    lines = [_show_line(s) for s in shows[:15]]
    if len(shows) > 15:
        lines.append(f"…and {len(shows) - 15} more")
    return Alert(
        kind="bookings_open",
        watch=watch.name,
        title=f"🚨 Bookings OPEN — {shows[0].movie_name} on {d:%a %d %b} ({len(shows)} shows)",
        body="\n".join(lines),
        url=shows[0].booking_url,
        key=f"bookings_open:{watch.name}:{d.isoformat()}",
    )


def _show_line(s: Show) -> str:
    screen = f" · {s.screen_name}" if s.screen_name else ""
    status = "" if s.status in (ShowStatus.AVAILABLE, ShowStatus.UNKNOWN) else f" [{s.status.value.replace('_', ' ')}]"
    return f"{s.start:%a %d %b %I:%M %p} · {s.venue_name}{screen} · {s.format}{status}"


# ---------------------------------------------------------------- seats


def diff_seats(
    watch: Watch,
    show: Show,
    prev: SeatMap | None,
    cur: SeatMap,
) -> list[Alert]:
    f = watch.seats
    now = _usable(cur, f)
    before = _usable(prev, f) if prev else set()

    if "specific_seats" in watch.alerts and f.exact:
        exact_alert = _exact_alert(watch, show, f, now, before, first=prev is None)
        if exact_alert:
            return [exact_alert]  # don't also send the fallback in the same check

    # General "seats freed" alert (also the fallback for specific seats).
    # Only on a real change, never on the first look at a show, otherwise every
    # newly released show would trigger it.
    if prev is None or not ("seats" in watch.alerts or f.has_fallback):
        return []
    freed = now - before
    if not freed:
        return []
    if f.min_adjacent > 1:
        blocks = [b for b in _adjacent_blocks(cur, now, f.min_adjacent) if set(b) & freed]
        if not blocks:
            return []
        shown = ", ".join("–".join([b[0], b[-1]]) for b in blocks[:5])
        return [
            Alert(
                kind="seats",
                watch=watch.name,
                title=f"💺 {f.min_adjacent}+ seats together freed — {show.movie_name}",
                body=f"{_show_line(show)}\nBlocks: {shown}",
                url=show.booking_url,
                key=f"seats:{show.provider}:{show.show_id}:{','.join(sorted(freed))}",
            )
        ]
    ids = _sort_ids(freed)
    listed = ", ".join(ids[:MAX_SEATS_LISTED]) + (f" +{len(ids) - MAX_SEATS_LISTED}" if len(ids) > MAX_SEATS_LISTED else "")
    return [
        Alert(
            kind="seats",
            watch=watch.name,
            title=f"💺 {len(ids)} seat(s) freed — {show.movie_name}",
            body=f"{_show_line(show)}\nSeats: {listed}",
            url=show.booking_url,
            key=f"seats:{show.provider}:{show.show_id}:{','.join(ids)}",
        )
    ]


def _exact_alert(watch, show, f: SeatFilter, now, before, first) -> Alert | None:
    wanted = set(f.exact)
    if f.match == "all":
        ok_now = wanted <= now
        ok_before = wanted <= before
        if not ok_now or (ok_before and not first):
            return None
        hit = _sort_ids(wanted)
    else:
        hit_set = (wanted & now) - (set() if first else before)
        if not hit_set:
            return None
        hit = _sort_ids(hit_set)
    verb = "available" if first else "just freed"
    return Alert(
        kind="specific_seats",
        watch=watch.name,
        title=f"⭐ Your seats {', '.join(hit)} are {verb} — {show.movie_name}",
        body=_show_line(show),
        url=show.booking_url,
        key=f"specific_seats:{show.provider}:{show.show_id}:{','.join(hit)}",
    )


def _usable(m: SeatMap | None, f: SeatFilter) -> set[str]:
    if m is None:
        return set()
    out = set()
    for sid, s in m.seats.items():
        if s.state != SeatState.AVAILABLE:
            continue
        if sid in f.exact:
            out.add(sid)  # exact seats ignore the fallback filters
            continue
        if f.rows and s.row not in f.rows:
            continue
        if f.categories and s.category.upper() not in f.categories:
            continue
        if f.max_price is not None and s.price is not None and s.price > f.max_price:
            continue
        out.add(sid)
    return out


def _adjacent_blocks(m: SeatMap, usable: set[str], n: int) -> list[list[str]]:
    rows: dict[str, list[Seat]] = defaultdict(list)
    for sid in usable:
        s = m.seats[sid]
        rows[s.row].append(s)
    blocks = []
    for row in sorted(rows):
        seats = sorted(rows[row], key=lambda s: s.position)
        run = [seats[0]]
        for s in seats[1:]:
            if s.position == run[-1].position + 1:
                run.append(s)
            else:
                if len(run) >= n:
                    blocks.append([x.id for x in run])
                run = [s]
        if len(run) >= n:
            blocks.append([x.id for x in run])
    return blocks


def _sort_ids(ids) -> list[str]:
    from .models import parse_seat_id

    return sorted(ids, key=lambda i: parse_seat_id(i))
