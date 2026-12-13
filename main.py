#!/usr/bin/env python3
"""GDPS-Py launcher.

  python main.py                      start game server + control panel (opens your browser)
  python main.py --no-browser         same, without opening a browser
  python main.py patch FILE URL       patch GeometryDash.exe / .apk / .ipa / .so from the command line
"""
from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("GDPS-Py needs Python 3.11 or newer")

from gdps import __version__, patcher
from gdps.admin import Admin
from gdps.config import Config
from gdps.server import GDServer

HERE = Path(__file__).resolve().parent


def cmd_patch(a):
    extras = [tuple(x) for x in (a.extra or [])]
    try:
        dst, rep = patcher.patch_file(
            a.file, a.url, a.output, a.package, a.keep_signature, extras,
            omnimenu_dir=a.omnimenu)
    except patcher.PatchError as e:
        sys.exit(f"error: {e}")
    print(f"Patched copy written to: {dst}\n{rep.text()}")


def cmd_run(a):
    cfg = Config(a.data)
    if a.host:
        cfg.update({"host": a.host})
    if a.port:
        upd = {"port": a.port}
        if cfg.get("public_url") == f"http://127.0.0.1:{cfg.get('port')}":
            upd["public_url"] = f"http://127.0.0.1:{a.port}"
        cfg.update(upd)
    game = GDServer(cfg)
    admin = Admin(cfg, game)
    if not a.no_autostart:
        game.start()
    port = admin.start()
    url = f"http://127.0.0.1:{port}/"
    print(f"GDPS-Py {__version__}\n  game server : {cfg.get('host')}:{game.bound_port}  (players use {cfg.get('public_url')})"
          f"\n  control panel: {url}\n  data folder : {cfg.data_dir}\nPress Ctrl+C to quit.")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        game.stop()
        admin.stop()


def main():
    ap = argparse.ArgumentParser(description="GDPS-Py")
    ap.add_argument("--data", default=str(HERE / "data"), help="data folder (default: ./data, keeps the server portable)")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-autostart", action="store_true", help="do not start the game server automatically")
    sub = ap.add_subparsers(dest="cmd")
    pp = sub.add_parser("patch", help="patch a GD binary to use your server")
    pp.add_argument("file")
    pp.add_argument("url", help="e.g. http://192.168.1.50:8080")
    pp.add_argument("-o", "--output")
    pp.add_argument("--package",
                    help="Android package or iOS CFBundleIdentifier (same length as original)")
    pp.add_argument("--keep-signature", action="store_true")
    pp.add_argument("--extra", nargs=2, action="append", metavar=("OLD", "NEW"),
                    help="additional same-length string to replace (plain and base64), repeatable")
    pp.add_argument("--omnimenu", metavar="DIR",
                    help="path to OmniMenu build folder (contains libmenu.so + resources/). "
                         "Injects the library and assets into the APK; you still need the smali edits.")
    a = ap.parse_args()
    (cmd_patch if a.cmd == "patch" else cmd_run)(a)


if __name__ == "__main__":
    main()
