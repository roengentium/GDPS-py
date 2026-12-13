"""The game-facing HTTP server (what the patched Geometry Dash client talks to)."""
from __future__ import annotations

import collections
import re
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import handlers
from .config import Config
from .db import connect, init_db

_SLASHES = re.compile(r"/{2,}")


class LogBuffer:
    """Thread-safe ring buffer the control panel reads from."""

    def __init__(self, maxlen: int = 1000):
        self._d = collections.deque(maxlen=maxlen)
        self._n = 0
        self._lock = threading.Lock()

    def add(self, msg: str) -> None:
        with self._lock:
            self._n += 1
            self._d.append((self._n, time.strftime("%H:%M:%S"), msg))

    def since(self, n: int):
        with self._lock:
            return [x for x in self._d if x[0] > n]


class GDServer:
    def __init__(self, cfg: Config, log: LogBuffer | None = None):
        self.cfg = cfg
        self.log = log or LogBuffer()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        init_db(cfg.db_path)

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self) -> None:
        if self._httpd:
            return
        server = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "GDPS-Py"
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):  # silence default stderr logging
                pass

            def _send(self, code: int, body: bytes, ctype="text/plain; charset=utf-8"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _params(self, body: bytes) -> dict:
                pairs = urllib.parse.parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True)
                return {k: v for k, v in reversed(pairs)}

            def _dispatch(self, body: bytes, query: str):
                path = urllib.parse.urlsplit(self.path).path
                path = _SLASHES.sub("/", path)        # patched URLs are padded with extra slashes
                params = self._params(query.encode()) if query else {}
                params.update(self._params(body))
                ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

                if path.startswith("/songs/"):
                    return self._serve_song(path)
                if path in ("/", ""):
                    return self._send(200, f"{server.cfg.get('server_name')} - GDPS-Py is running\n".encode())

                handler = handlers.ROUTES.get(handlers.normalise(path))
                if handler is None:
                    server.log.add(f"{ip} 404 {path}")
                    return self._send(404, b"-1")
                db = connect(server.cfg.db_path)
                try:
                    out = handler(handlers.Ctx(server.cfg, db, ip), params)
                except Exception:
                    server.log.add(f"ERROR in {path}: {traceback.format_exc().splitlines()[-1]}")
                    traceback.print_exc()
                    out = "-1"
                finally:
                    db.close()
                server.log.add(f"{ip} {handlers.normalise(path)} -> {str(out)[:40]!r}")
                self._send(200, str(out).encode("utf-8"))

            def _serve_song(self, path: str):
                name = urllib.parse.unquote(path[len("/songs/"):])
                f = (server.cfg.songs_dir / name).resolve()
                if f.parent != server.cfg.songs_dir.resolve() or not f.is_file():
                    return self._send(404, b"not found")
                self._send(200, f.read_bytes(), "application/octet-stream")

            def do_GET(self):
                self._dispatch(b"", urllib.parse.urlsplit(self.path).query)

            def do_POST(self):
                limit = int(server.cfg.get("max_body_mb")) * 1024 * 1024
                n = int(self.headers.get("Content-Length") or 0)
                if n > limit:
                    self.close_connection = True
                    return self._send(413, b"-1")
                self._dispatch(self.rfile.read(n), "")

        self._httpd = ThreadingHTTPServer((self.cfg.get("host"), int(self.cfg.get("port"))), Handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        self.log.add(f"server started on {self.cfg.get('host')}:{self._httpd.server_address[1]}")

    @property
    def bound_port(self) -> int | None:
        return self._httpd.server_address[1] if self._httpd else None

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
            self.log.add("server stopped")
