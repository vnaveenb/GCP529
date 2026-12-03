"""One polling cycle, plus the forever loop around it."""

from __future__ import annotations

import logging
import random
import time
from datetime import date, datetime, timedelta

from .config import Config, Watch
from .diff import Alert, diff_seats, diff_shows
from .matching import show_matches
from .models import SeatMap, Show
from .notify import Notifier
from .providers.base import Provider, ProviderBlocked
from .store import Store

log = logging.getLogger(__name__)

ALERT_COOLDOWN_S = 30 * 60
MAX_SEAT_MAPS_PER_WATCH = 20  # politeness cap per cycle


class Tracker:
    def __init__(self, cfg: Config, providers: dict[str, Provider], store: Store, notifier: Notifier,
                 now=datetime.now):
        self.cfg = cfg
        self.providers = providers
        self.store = store
        self.notifier = notifier
        self.now = now

    # ---------------------------------------------------------------- cycle

    def run_once(self) -> list[Alert]:
        sent: list[Alert] = []
        cache: dict[tuple, list[Show]] = {}  # (provider, movie, date) -> shows, per cycle
        for watch in self.cfg.watches:
            if not watch.enabled:
                continue
            provider = self.providers.get(watch.provider)
            if provider is None:
                log.warning("watch %r: no provider %r configured", watch.name, watch.provider)
                continue
            sent += self._check_watch(watch, provider, cache)
        return sent

    def _dates(self, watch: Watch) -> list[date]:
        today = self.now().date()
        if watch.dates:
            return [d for d in watch.dates if d >= today]
        return [today + timedelta(days=i) for i in range(self.cfg.days_ahead)]

    def _check_watch(self, watch: Watch, provider: Provider, cache) -> list[Alert]:
        now = self.now()
        cur: dict[str, Show] = {}
        for d in self._dates(watch):
            ck = (provider.name, watch.movie.lower(), d)
            if ck not in cache:
                cache[ck] = provider.shows_for_movie(self.cfg.city, watch.movie, d)
            for s in cache[ck]:
                if s.start > now and show_matches(watch, s):
                    cur[s.show_id] = s

        key = f"shows:{watch.name}"
        prev_raw = self.store.get(key)
        prev = {k: Show.from_dict(v) for k, v in prev_raw.items()} if prev_raw is not None else None
        alerts = diff_shows(watch, prev, cur)
        if prev is None:
            self._send_summary(watch, cur)

        if watch.wants_seat_maps:
            soonest = sorted(cur.values(), key=lambda s: s.start)[:MAX_SEAT_MAPS_PER_WATCH]
            for s in soonest:
                skey = f"seats:{watch.name}:{s.provider}:{s.show_id}"
                old_raw = self.store.get(skey)
                old = SeatMap.from_dict(old_raw) if old_raw else None
                try:
                    new = provider.seat_map(s)
                except ProviderBlocked:
                    raise
                except Exception:  # one bad show shouldn't stop the rest
                    log.exception("seat map failed for %s", s.label())
                    continue
                alerts += diff_seats(watch, s, old, new)
                self.store.put(skey, new.to_dict())

        self.store.put(key, {k: v.to_dict() for k, v in cur.items()})
        return self._deliver(alerts)

    def _send_summary(self, watch: Watch, cur: dict[str, Show]) -> None:
        if cur:
            dates = sorted({s.show_date for s in cur.values()})
            txt = (f"👀 Now watching: {watch.name}\n"
                   f"{len(cur)} matching show(s) already listed on "
                   + ", ".join(f"{d:%d %b}" for d in dates))
        else:
            txt = f"👀 Now watching: {watch.name}\nNo matching shows listed yet. I'll ping you when they appear."
        self.notifier.send(txt)

    def _deliver(self, alerts: list[Alert]) -> list[Alert]:
        sent = []
        for a in alerts:
            if a.key and not self.store.should_send(a.key, ALERT_COOLDOWN_S):
                continue
            self.notifier.send(a.text())
            if a.key:
                self.store.mark_sent(a.key)
            sent.append(a)
            log.info("alert sent: %s", a.title)
        return sent

    # ---------------------------------------------------------------- loop

    def run_forever(self) -> None:
        backoff_s = 0.0
        blocked_notified = False
        while True:
            started = time.monotonic()
            try:
                self.run_once()
                if blocked_notified:
                    self.notifier.send("✅ ShowTracker is unblocked and checking again.")
                backoff_s, blocked_notified = 0.0, False
            except ProviderBlocked as e:
                backoff_s = min(max(backoff_s * 2, 10 * 60), 2 * 3600)
                log.warning("blocked: %s; backing off %.0f min", e, backoff_s / 60)
                if not blocked_notified:
                    self.notifier.send(f"⚠️ ShowTracker is being blocked by the site ({e}). "
                                       f"Backing off; will keep retrying.")
                    blocked_notified = True
            except Exception:
                log.exception("cycle failed")
            base = self.cfg.poll_minutes * 60
            delay = backoff_s or base * random.uniform(1 - self.cfg.jitter, 1 + self.cfg.jitter)
            delay = max(30.0, delay - (time.monotonic() - started))
            log.info("next check in %.1f min", delay / 60)
            time.sleep(delay)
