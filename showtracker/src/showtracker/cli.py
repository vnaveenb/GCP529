"""Command line entry point.

    python -m showtracker check-config   validate config.yaml
    python -m showtracker test-notify    send a test Telegram message
    python -m showtracker once           run one check cycle
    python -m showtracker run            check forever (every poll_minutes)

Add --fake DIR to use the fake provider (JSON files) instead of BookMyShow.
"""

from __future__ import annotations

import argparse
import logging
import sys

from .config import Config
from .notify import make_notifier
from .store import Store
from .tracker import Tracker


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="showtracker")
    p.add_argument("command", choices=["check-config", "test-notify", "once", "run"])
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--fake", metavar="DIR", help="use the fake provider reading JSON from DIR")
    p.add_argument("--headed", action="store_true", help="show the browser window (debugging)")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if a.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = Config.load(a.config)

    if a.command == "check-config":
        print(f"city={cfg.city} poll={cfg.poll_minutes}min watches={len(cfg.watches)}")
        for w in cfg.watches:
            print(f"  - {w.name}: movie={w.movie!r} venues={w.venues or 'any'} "
                  f"screens={w.screens or 'any'} formats={w.formats or 'any'} alerts={w.alerts}"
                  + (f" seats={w.seats.exact}" if w.seats.exact else ""))
        print("telegram:", "configured" if cfg.telegram_token and cfg.telegram_chat_id else "NOT set (console output)")
        return 0

    notifier = make_notifier(cfg.telegram_token, cfg.telegram_chat_id)
    if a.command == "test-notify":
        notifier.send("✅ ShowTracker test message: notifications work.")
        return 0

    if a.fake:
        from .providers.fake import FakeProvider
        provider = FakeProvider(a.fake)
    else:
        from .providers.bookmyshow import BookMyShow
        provider = BookMyShow(headless=not a.headed)

    tracker = Tracker(cfg, {provider.name: provider}, Store(cfg.db_path), notifier)
    try:
        if a.command == "once":
            sent = tracker.run_once()
            print(f"{len(sent)} alert(s) sent")
        else:
            tracker.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        provider.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
