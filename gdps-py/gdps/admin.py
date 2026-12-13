"""Central control panel: a local-only web UI + JSON API that manages the game server."""
from __future__ import annotations

import json
import secrets
import shutil
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, logic, patcher
from .config import Config
from .db import connect
from .server import GDServer
from .ui_html import PAGE


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


class Admin:
    def __init__(self, cfg: Config, game: GDServer):
        self.cfg, self.game = cfg, game
        self.token = secrets.token_urlsafe(24)
        self._httpd: ThreadingHTTPServer | None = None

    # ------------------------------------------------------------ API methods
    def db(self):
        return connect(self.cfg.db_path)

    def state(self):
        db = self.db()
        try:
            n = lambda t: db.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
            return {"version": __version__, "running": self.game.running, "port": self.game.bound_port,
                    "config": self.cfg.all(), "data_dir": str(self.cfg.data_dir),
                    "counts": {"accounts": n("accounts"), "levels": n("levels"), "songs": n("songs"),
                               "comments": n("comments")}}
        finally:
            db.close()

    def server_action(self, action):
        if action == "start":
            self.game.start()
        elif action == "stop":
            self.game.stop()
        elif action == "restart":
            self.game.stop()
            self.game.start()
        else:
            raise ApiError("unknown action")
        return self.state()

    def accounts(self, q=""):
        db = self.db()
        try:
            rows = db.execute(
                "SELECT a.id,a.username,a.email,a.is_mod,a.banned,a.created,u.stars,u.demons,u.creator_points "
                "FROM accounts a LEFT JOIN users u ON u.account_id=a.id WHERE a.username LIKE ? "
                "ORDER BY a.id DESC LIMIT 200", (f"%{q}%",)).fetchall()
            return [dict(r) for r in rows]
        finally:
            db.close()

    def create_account(self, b):
        db = self.db()
        try:
            r = logic.create_account(db, b.get("username", ""), b.get("password", ""), b.get("email", ""),
                                     "admin", int(b.get("is_mod", 0)))
            if r < 0:
                raise ApiError({-2: "username taken", -3: "email taken", -4: "username must be 3-20 letters/digits",
                                -5: "password must be 6-64 characters", -6: "invalid email"}[r])
            return {"id": r}
        finally:
            db.close()

    def set_account(self, aid, b):
        db = self.db()
        try:
            if "is_mod" in b:
                db.execute("UPDATE accounts SET is_mod=? WHERE id=?", (max(0, min(2, int(b["is_mod"]))), aid))
            if "banned" in b:
                db.execute("UPDATE accounts SET banned=? WHERE id=?", (1 if b["banned"] else 0, aid))
                db.execute("UPDATE users SET hidden_lb=? WHERE account_id=?", (1 if b["banned"] else 0, aid))
            if b.get("password") and not logic.set_password(db, aid, b["password"]):
                raise ApiError("password must be at least 6 characters")
            return {"ok": True}
        finally:
            db.close()

    def levels(self, q=""):
        db = self.db()
        try:
            like = f"%{q}%"
            rows = db.execute(
                "SELECT l.id,l.name,u.username,l.stars,l.featured,l.epic,l.downloads,l.likes,l.reports,"
                "l.objects,l.unlisted FROM levels l JOIN users u ON u.id=l.user_id "
                "WHERE l.name LIKE ? OR u.username LIKE ? OR CAST(l.id AS TEXT)=? ORDER BY l.id DESC LIMIT 200",
                (like, like, q)).fetchall()
            return [dict(r) for r in rows]
        finally:
            db.close()

    def rate(self, lid, b):
        db = self.db()
        try:
            if not logic.rate_level(db, lid, int(b.get("stars", 0)), bool(b.get("featured")), bool(b.get("epic"))):
                raise ApiError("no such level", 404)
            return {"ok": True}
        finally:
            db.close()

    def delete_level(self, lid):
        db = self.db()
        try:
            if not logic.delete_level(db, lid):
                raise ApiError("no such level", 404)
            return {"ok": True}
        finally:
            db.close()

    def songs(self):
        db = self.db()
        try:
            return [dict(r) for r in db.execute("SELECT * FROM songs ORDER BY id DESC")]
        finally:
            db.close()

    def add_song(self, b):
        name, artist = b.get("name", ""), b.get("artist", "Unknown")
        url, path = (b.get("url") or "").strip(), (b.get("file_path") or "").strip()
        size = 0.0
        if path:
            src = Path(path)
            if not src.is_file():
                raise ApiError(f"file not found: {path}")
            dest = self.cfg.songs_dir / src.name
            shutil.copyfile(src, dest)
            size = round(dest.stat().st_size / 1048576, 2)
            url = f"{self.cfg.get('public_url').rstrip('/')}/songs/{urllib.parse.quote(src.name)}"
            name = name or src.stem
        if not url or not name:
            raise ApiError("need a name and either a URL or a file path")
        db = self.db()
        try:
            return {"id": logic.add_song(db, name, url, artist, size)}
        finally:
            db.close()

    def delete_song(self, sid):
        db = self.db()
        try:
            db.execute("DELETE FROM songs WHERE id=?", (sid,))
            return {"ok": True}
        finally:
            db.close()

    def daily(self):
        db = self.db()
        try:
            return [dict(r) for r in db.execute(
                "SELECT d.*, l.name FROM daily d LEFT JOIN levels l ON l.id=d.level_id ORDER BY d.start_ts DESC LIMIT 50")]
        finally:
            db.close()

    def queue_daily(self, b):
        db = self.db()
        try:
            if not logic.queue_daily(db, int(b.get("level_id", 0)), 1 if int(b.get("type", 0)) else 0):
                raise ApiError("no such level", 404)
            return {"ok": True}
        finally:
            db.close()

    def set_config(self, b):
        self.cfg.update(b)
        return self.state()

    def patch_path(self, b):
        extras = [tuple(x) for x in b.get("extras", [])]
        try:
            dst, rep = patcher.patch_file(b.get("path", ""), b.get("url") or self.cfg.get("public_url"),
                                          b.get("output") or None, b.get("package") or None,
                                          bool(b.get("keep_signature")), extras)
        except patcher.PatchError as e:
            raise ApiError(str(e))
        return {"output": str(dst), "report": rep.text()}

    # --------------------------------------------------------------- HTTP ---
    def start(self, open_browser=False):
        admin = self
        port = int(self.cfg.get("admin_port"))

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _host_ok(self):
                host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
                return host in ("127.0.0.1", "localhost", "::1")

            def _json(self, obj, code=200):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method):
                u = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                if not self._host_ok():                       # DNS-rebinding guard
                    return self._json({"error": "forbidden"}, 403)
                if method == "GET" and u.path == "/":
                    body = PAGE.replace("__TOKEN__", admin.token).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return self.wfile.write(body)
                if not u.path.startswith("/api/") or self.headers.get("X-Admin-Token") != admin.token:
                    return self._json({"error": "forbidden"}, 403)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                try:
                    if u.path == "/api/patch/upload" and method == "POST":
                        return self._patch_upload(raw, q)
                    body = json.loads(raw) if raw else {}
                    self._json(admin._route(method, u.path, q, body))
                except ApiError as e:
                    self._json({"error": str(e)}, e.code)
                except (ValueError, KeyError, TypeError) as e:
                    self._json({"error": f"bad request: {e}"}, 400)
                except Exception as e:  # noqa
                    self._json({"error": f"internal error: {e}"}, 500)

            def _patch_upload(self, raw, q):
                import io
                import zipfile
                name = Path(q.get("name", "GeometryDash.exe")).name
                rep = patcher.Report()
                url = q.get("url") or admin.cfg.get("public_url")
                try:
                    if zipfile.is_zipfile(io.BytesIO(raw)) and name.lower().endswith((".apk", ".ipa", ".zip")):
                        out = patcher.patch_zip(raw, url, rep, q.get("package") or None)
                    else:
                        out = patcher.patch_bytes(raw, url, name, rep)
                    if rep.total == 0:
                        raise patcher.PatchError("no server URL found in this file")
                except patcher.PatchError as e:
                    return self._json({"error": str(e)}, 400)
                stem, dot, ext = name.rpartition(".")
                outname = f"{stem}.gdps.{ext}" if dot else name + ".gdps"
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{outname}"')
                self.send_header("X-Patch-Report", urllib.parse.quote(rep.text()))
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self._httpd.daemon_threads = True
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return self._httpd.server_address[1]

    def stop(self):
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def _route(self, method, path, q, b):
        parts = [p for p in path.split("/") if p][1:]      # drop "api"
        key = (method, parts[0] if parts else "")
        n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        act = parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 and n is None else "")
        if key == ("GET", "state"):
            return self.state()
        if key == ("POST", "server"):
            return self.server_action(b.get("action"))
        if key == ("GET", "logs"):
            return [[i, t, m] for i, t, m in self.game.log.since(int(q.get("since", 0)))]
        if parts[0] == "accounts":
            if method == "GET":
                return self.accounts(q.get("q", ""))
            if n is None:
                return self.create_account(b)
            return self.set_account(n, b)
        if parts[0] == "levels":
            if method == "GET":
                return self.levels(q.get("q", ""))
            if act == "rate":
                return self.rate(n, b)
            if act == "delete":
                return self.delete_level(n)
        if parts[0] == "songs":
            if method == "GET":
                return self.songs()
            if act == "delete":
                return self.delete_song(n)
            return self.add_song(b)
        if parts[0] == "daily":
            return self.daily() if method == "GET" else self.queue_daily(b)
        if parts[0] == "config" and method == "POST":
            return self.set_config(b)
        if parts[0] == "patch" and method == "POST":
            return self.patch_path(b)
        raise ApiError("not found", 404)
