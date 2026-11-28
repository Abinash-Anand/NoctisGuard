"""Night history in SQLite (runs on a server in production): every log.event of every run, for the Morning Log."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "history.sqlite"


class History:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.environ.get("NOCTIS_HISTORY_DB") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        with self._lock, self._db:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, started_at REAL NOT NULL, night_id TEXT, layout_id TEXT);
                CREATE TABLE IF NOT EXISTS events (
                    n INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id), payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS events_run ON events(run_id);
                CREATE TABLE IF NOT EXISTS beacons (
                    layout TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL);
            """)

    def start_run(self, night_id: str, layout_id: str) -> str:
        run_id = f"run-{uuid.uuid4().hex}"
        with self._lock, self._db:
            self._db.execute("INSERT INTO runs (id, started_at, night_id, layout_id) VALUES (?, ?, ?, ?)",
                             (run_id, time.time(), night_id, layout_id))
        return run_id

    def add_event(self, run_id: str, event: dict[str, Any]) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO events (run_id, payload) VALUES (?, ?)", (run_id, json.dumps(event)))

    def events(self, run_id: str | None = None) -> dict[str, Any]:
        """{runId, events}: the given run, or the latest run if run_id is None."""
        with self._lock:
            if run_id is None:
                row = self._db.execute("SELECT id FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
                run_id = row[0] if row else ""
            rows = self._db.execute("SELECT payload FROM events WHERE run_id = ? ORDER BY n", (run_id,)).fetchall()
        return {"runId": run_id, "events": [json.loads(r[0]) for r in rows]}

    def beacons(self, layout: str):
        with self._lock:
            row = self._db.execute("SELECT revision,payload FROM beacons WHERE layout=?", (layout,)).fetchone()
        return (row[0], json.loads(row[1])) if row else (0, None)

    def save_beacons(self, layout: str, revision: int, pins: list) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO beacons VALUES (?,?,?)", (layout, revision, json.dumps(pins)))

    def close(self) -> None:
        with self._lock:
            self._db.close()
