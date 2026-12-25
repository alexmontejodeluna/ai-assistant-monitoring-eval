"""SQLite memory of the service. Keeps numbers and alarms, never the question, the passages or the answer."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from dataclasses import asdict
from pathlib import Path

from .monitor import Alarm, Monitor

SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (n INTEGER PRIMARY KEY, at REAL NOT NULL, release TEXT, signals TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS controls (n INTEGER PRIMARY KEY, at REAL NOT NULL, answers INTEGER NOT NULL, passed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS alarms (n INTEGER PRIMARY KEY, at REAL NOT NULL, release TEXT, answer INTEGER NOT NULL, source TEXT NOT NULL,
  direction TEXT NOT NULL, reference REAL NOT NULL, recent REAL NOT NULL);
CREATE TABLE IF NOT EXISTS state (one INTEGER PRIMARY KEY CHECK (one = 1), monitor TEXT NOT NULL);
"""


class Store:
    def __init__(self, path: str | Path, monitor: Monitor):
        """Opens the file. If it already holds a monitor, goes on from there; the thresholds must be the same ones."""
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        saved = self.db.execute("SELECT monitor FROM state").fetchone()
        self.monitor = Monitor.load(saved[0]) if saved else monitor
        if saved and (self.monitor.names, self.monitor.limit) != (monitor.names, monitor.limit):
            raise ValueError(f"{path} belongs to a monitor with other thresholds; start a new file after recalibrating")

    def _save(self, statement: str, values: tuple, alarms: list[Alarm], release: str | None) -> None:
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute(statement, (now, *values))
            for a in alarms:
                self.db.execute("INSERT INTO alarms (at, release, answer, source, direction, reference, recent) VALUES (?,?,?,?,?,?,?)",
                                (now, release, a.answer, a.source, a.direction, a.reference, a.recent))
            self.db.execute("INSERT INTO state VALUES (1, ?) ON CONFLICT (one) DO UPDATE SET monitor = excluded.monitor", (self.monitor.state(),))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def answer(self, signals: dict[str, float], release: str | None = None) -> list[Alarm]:
        with self.lock:
            alarms = self.monitor.answer(signals)
            clean = {k: None if math.isnan(v) else round(v, 5) for k, v in signals.items()}
            self._save("INSERT INTO answers (at, release, signals) VALUES (?,?,?)", (release, json.dumps(clean)), alarms, release)
            return alarms

    def control(self, passed: bool, release: str | None = None) -> list[Alarm]:
        with self.lock:
            alarms = self.monitor.control(passed)
            self._save("INSERT INTO controls (at, answers, passed) VALUES (?,?,?)", (self.monitor.seen, int(passed)), alarms, release)
            return alarms

    def alarms(self, limit: int = 50) -> list[dict]:
        with self.lock:
            cursor = self.db.execute("SELECT at, release, answer, source, direction, reference, recent FROM alarms ORDER BY n DESC LIMIT ?", (limit,))
            return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor]

    def status(self) -> dict:
        with self.lock:
            m = self.monitor
            signals = {}
            for i, name in enumerate(m.names):
                recent = [x for x in m._recent[name]]
                signals[name] = {"reference": round(m.mean[i], 4), "recent": round(sum(recent) / len(recent), 4) if recent else None,
                                 "towards_alarm": round(max(m.up[i], m.down[i]) / m.limit[i], 3)}
            return {"answers": m.seen, "alarms": len(m.alarms), "signals": signals,
                    "controls": {"in_window": len(m.controls), "failed": m.controls.count(0)}}


def as_dicts(alarms: list[Alarm]) -> list[dict]:
    return [asdict(a) for a in alarms]
