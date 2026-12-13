# GDPS-Py

A Geometry Dash private server in pure Python (3.11+, **standard library only**, no pip installs),
with a central control panel and a binary patcher. Modelled on
[Cvolton/GMDprivateServer](https://github.com/Cvolton/GMDprivateServer) (GPL-3.0), so this project is
GPL-3.0 too. Not affiliated with RobTop Games.

## Run it

    python main.py            # Windows: double-click run.bat

This starts the game server (default `127.0.0.1:8080`) and opens the control panel
(`http://127.0.0.1:8081`, local only). Everything lives in `./data` (SQLite DB, config, hosted songs),
so the whole folder is portable: copy it to a USB stick and go. For a fully self-contained Windows build,
unzip the *Python 3.11 embeddable package* into `.\python\` — `run.bat` picks it up automatically.

For other devices to connect, set **Listen address** to `0.0.0.0` and **Public URL** to your LAN/public
address in *Settings*, then restart the game server.

## Control panel tabs

Dashboard (start/stop, live request log) · Accounts (create, mod/elder-mod, ban, reset password) ·
Levels (rate, feature, epic, delete) · Songs (custom songs by URL or uploaded file) ·
Daily (queue daily/weekly levels) · Patcher · Settings.

## Patching the game

Same method as the community guide, automated. It overwrites the original server URL inside the game
binary, both as plain text and base64 (2.1+), keeping the file the exact same length (a shorter URL is
padded with `/`; the server ignores repeated slashes). Your URL may be at most 33 characters
(`http://www.boomlings.com/database`), e.g. `http://192.168.1.50:8080`.

    python main.py patch GeometryDash.exe http://192.168.1.50:8080
    python main.py patch gd.apk http://192.168.1.50:8080 [--package com.robtopx.geometryjumq]
    python main.py patch gd.ipa http://192.168.1.50:8080

Output is a new `*.gdps.*` file; the original is never touched. If nothing is found the tool says so.
Use `--extra OLD NEW` (same length) for extra strings such as a CDN host.

* **Windows .exe**: works immediately.
* **Android .apk / iOS .ipa** (same process, the native binary inside the package is patched): the old
  signature is removed, so you must re-sign.
  Android: `zipalign -p 4 in.apk out.apk` then `apksigner sign --ks my.jks out.apk`.
  iOS: sideload with Sideloadly/AltStore (they re-sign; they can also change the bundle id).
* `--package` renames the Android package so it installs next to the original. Same length required.

## What is implemented

Accounts (register/login, GJP and GJP2), cloud save/sync, user score/stats, profiles, user search,
leaderboards (top/creators), level upload/update/download/browse/search, daily/weekly, ratings,
creator points, likes, level + profile comments, per-level scores, custom songs, reports, mod access.

**Stubbed (return "empty"):** friends, private messages, chests/quests, map packs, gauntlets, level lists.

## Honest caveats

* Written against the documented protocol and Cvolton's layout, and verified with automated tests that
  drive a real server over HTTP (`python -m unittest discover -s tests -t .`). It has **not** been tested
  with a real Geometry Dash client. Response details for your exact GD version may need tweaking;
  2.1/2.2 are the targets, 1.x–2.0 are not covered.
* Binary offsets/strings differ between GD builds. If the patcher reports nothing found, send the report.
* Passwords are scrypt-hashed; the GJP2 value the game sends on every request is stored as well (that
  is inherent to the protocol). Do not expose the server to the internet without a reverse proxy/HTTPS.
