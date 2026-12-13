# GDPS-Py

A Geometry Dash private server written in pure Python (3.11+, **standard library only** — no pip installs).

Includes a control panel and a binary patcher for Windows, Android, and iOS clients.

Inspired by [Cvolton/GMDprivateServer](https://github.com/Cvolton/GMDprivateServer) (GPL-3.0).  
**Not affiliated with RobTop Games.**

---

## Features

- Accounts (register / login, GJP + GJP2)
- Cloud save / sync
- User profiles, scores, search, leaderboards
- Level upload / download / search / rate / feature / epic
- Daily & weekly levels
- Custom songs (by URL or uploaded file)
- Comments (level + profile)
- GMD / GMD2 level import
- Map packs & gauntlets
- Friends, friend requests, blocks
- Private messages
- Daily chests & simple quests
- Level lists
- Simple web control panel
- Binary patcher (Windows `.exe`, Android `.apk`, iOS `.ipa`)

**Still stubbed** (minor): comment history, top artists.

**Now implemented:** map packs, gauntlets, friends, friend requests, blocks, private messages, chests, quests, level lists.

---

## Quick start

```bash
python main.py
```

This starts:

- Game server → `http://127.0.0.1:8080` (default)
- Control panel → `http://127.0.0.1:8081` (opens in browser)

Everything lives in the `./data` folder (SQLite database, config, songs), so the whole project is portable.

### Useful flags

```bash
python main.py --host 0.0.0.0 --port 8080
python main.py --no-browser
python main.py --no-autostart
```

For other devices to connect, set **Listen address** to `0.0.0.0` and **Public URL** to your LAN/public address in the control panel → Settings, then restart the game server.

---

## Patching clients

The patcher replaces the original Boomlings server URL inside the game binary (plain text + base64 for 2.1+).  
A shorter URL is padded with `/` characters so the binary size stays exactly the same.

**Maximum URL length: 33 characters**  
Example: `http://192.168.1.50:8080`

```bash
# Windows
python main.py patch GeometryDash.exe http://192.168.1.50:8080

# Android
python main.py patch gd.apk http://192.168.1.50:8080 --package com.robtopx.geometryjumq

# iOS
python main.py patch gd.ipa http://192.168.1.50:8080 --package com.example.gdpsxxxxxxx
```

Output is a new `*.gdps.*` file. The original is never modified.

### Extra options

| Flag | Description |
|------|-------------|
| `--package NAME` | Rename Android package or iOS `CFBundleIdentifier` (must be **same length** as original) |
| `--extra OLD NEW` | Extra same-length string replacement (plain + base64). Can be repeated |
| `--omnimenu DIR` | Inject OmniMenu (`libmenu.so` + resources) into an Android APK |
| `--keep-signature` | Don't strip the old signature (usually not useful) |
| `-o / --output` | Custom output path |

### After patching

**Android**
```bash
zipalign -p 4 input.apk output.apk
apksigner sign --ks my.jks output.apk
```

**iOS**  
Sideload with Sideloadly, AltStore, or SideStore (they re-sign the IPA).

### OmniMenu support (old Android only)

For Geometry Dash 1.0–1.7 you can inject [OmniMenu](https://github.com/AverageMaipuperson/gmd-omnimenu):

```bash
python main.py patch old.apk http://192.168.1.50:8080 --omnimenu /path/to/omnimenu
```

The folder must contain:
- `libmenu.so` (or `build/libmenu.so`)
- `resources/` (and optionally `resources-1.0/` / `resources-np4/`)

The patcher injects the library and assets.  
You still need to do the **smali edits** yourself (`loadLibrary("menu")` + store the Activity instance). See the OmniMenu README for the exact lines.

---

## Control panel

| Tab | What it does |
|-----|--------------|
| Dashboard | Start / stop server, live request log |
| Accounts | Create, promote, ban, reset password |
| Levels | Rate, feature, epic, delete, import `.gmd` / `.gmd2` |
| Songs | Add custom songs by URL or upload |
| Daily | Queue daily / weekly levels |
| Patcher | Web UI for the binary patcher |
| Settings | Host, port, public URL, registration, etc. |

---

## Project layout

```
gdps-py/
├── main.py              # entry point
├── gdps/
│   ├── server.py        # game server
│   ├── handlers.py      # endpoint handlers
│   ├── patcher.py       # binary patcher
│   ├── admin.py         # control panel backend
│   ├── ui_html.py       # control panel frontend
│   └── ...
├── data/                # created at runtime (portable)
│   ├── config.json
│   ├── gdps.sqlite3
│   └── songs/
├── tests/
├── run.bat / run.sh
└── README.md
```

---

## Requirements

- Python **3.11+**
- No third-party packages

On Windows you can drop the [Python embeddable package](https://www.python.org/downloads/windows/) into a `python/` folder next to `main.py` and use `run.bat`.

---

## Notes & limitations

- Written against the documented protocol and Cvolton’s layout. Automated tests pass, but it has **not** been heavily tested with real Geometry Dash clients of every version.
- Best target is **2.1 / 2.2**. Older clients (1.x–2.0) work for basic features but may hit missing endpoints.
- Binary strings differ between builds. If the patcher finds nothing, try `--extra` or send the report.
- Passwords are scrypt-hashed. The GJP2 value is also stored (required by the protocol). Do **not** expose the server to the public internet without a reverse proxy + HTTPS.

---

## License

GPL-3.0 (same as the project this was modelled after).
