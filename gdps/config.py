"""Persistent configuration + data directory layout (everything lives in one folder -> portable)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

DEFAULTS = {
    "host": "127.0.0.1",          # use 0.0.0.0 to accept LAN / internet players
    "port": 8080,
    "admin_port": 8081,           # control panel; always bound to 127.0.0.1
    "public_url": "http://127.0.0.1:8080",
    "server_name": "My GDPS",
    "open_registration": True,
    "max_body_mb": 64,
}


class Config:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "songs").mkdir(exist_ok=True)
        self.path = self.data_dir / "config.json"
        self._lock = threading.Lock()
        self._v = dict(DEFAULTS)
        if self.path.exists():
            try:
                self._v.update(json.loads(self.path.read_text("utf-8")))
            except (OSError, ValueError):
                pass
        else:
            self.save()

    @property
    def db_path(self) -> Path:
        return self.data_dir / "gdps.sqlite3"

    @property
    def songs_dir(self) -> Path:
        return self.data_dir / "songs"

    def get(self, key, default=None):
        return self._v.get(key, DEFAULTS.get(key, default))

    def all(self) -> dict:
        return dict(self._v)

    def update(self, values: dict) -> None:
        with self._lock:
            for k, v in values.items():
                if k in DEFAULTS:
                    want = type(DEFAULTS[k])
                    self._v[k] = want(v) if want is not bool else bool(v)
            self.save()

    def save(self) -> None:
        self.path.write_text(json.dumps(self._v, indent=2), "utf-8")
