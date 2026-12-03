"""SQLite state: last snapshot per key, and a log of sent alerts for dedupe."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    key TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sent_alerts (
    key TEXT PRIMARY KEY,
    sent_at REAL NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def get(self, key: str):
        row = self.db.execute("SELECT data FROM snapshots WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, data) -> None:
        self.db.execute(
            "INSERT INTO snapshots(key, data, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
            (key, json.dumps(data), time.time()),
        )
        self.db.commit()

    def delete_prefix(self, prefix: str) -> None:
        self.db.execute("DELETE FROM snapshots WHERE key LIKE ?", (prefix + "%",))
        self.db.commit()

    def should_send(self, key: str, cooldown_s: float) -> bool:
        """True if this alert key was never sent, or was sent longer than
        cooldown_s ago. A seat that frees, gets taken and frees again after the
        cooldown alerts again, which is what we want."""
        row = self.db.execute("SELECT sent_at FROM sent_alerts WHERE key = ?", (key,)).fetchone()
        return row is None or time.time() - row[0] > cooldown_s

    def mark_sent(self, key: str) -> None:
        self.db.execute(
            "INSERT INTO sent_alerts(key, sent_at) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET sent_at=excluded.sent_at",
            (key, time.time()),
        )
        self.db.commit()
