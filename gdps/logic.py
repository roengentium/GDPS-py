"""Shared operations used by both the game protocol handlers and the admin panel."""
from __future__ import annotations

import re

from . import crypto as C
from .db import now

USERNAME_RE = re.compile(r"^[A-Za-z0-9]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BAD_CHARS = re.compile(r"[:|#~\r\n\x00]")


def sanitize_text(s: str, maxlen: int) -> str:
    """Remove characters that would break the GD wire format."""
    return BAD_CHARS.sub("", s or "").strip()[:maxlen]


# ---- accounts / users ------------------------------------------------------

def create_account(db, username: str, password: str, email: str = "", ip: str = "",
                   is_mod: int = 0) -> int:
    """Returns the new account id (>0) or a GD error code (<0).

    -2 username taken, -3 email taken, -4 bad username, -5 bad password, -6 bad email.
    """
    if not USERNAME_RE.match(username or ""):
        return -4
    if len(password or "") < 6 or len(password) > 64:
        return -5
    if email and not EMAIL_RE.match(email):
        return -6
    if db.execute("SELECT 1 FROM accounts WHERE username=?", (username,)).fetchone():
        return -2
    if email and db.execute("SELECT 1 FROM accounts WHERE email=? COLLATE NOCASE", (email,)).fetchone():
        return -3
    cur = db.execute(
        "INSERT INTO accounts(username,pw_hash,gjp2,email,is_mod,created,ip) VALUES(?,?,?,?,?,?,?)",
        (username, C.hash_password(password), C.gjp2_of(password), email, is_mod, now(), ip))
    aid = cur.lastrowid
    db.execute("INSERT INTO users(account_id, username) VALUES(?,?)", (aid, username))
    return aid


def set_password(db, account_id: int, password: str) -> bool:
    if len(password) < 6:
        return False
    db.execute("UPDATE accounts SET pw_hash=?, gjp2=? WHERE id=?",
               (C.hash_password(password), C.gjp2_of(password), account_id))
    return True


def get_user_for_account(db, account_id: int):
    return db.execute("SELECT * FROM users WHERE account_id=?", (account_id,)).fetchone()


def get_or_create_user(db, acc, udid: str, username: str):
    """Registered account -> its user row. Otherwise a UDID-based guest user."""
    if acc is not None:
        row = get_user_for_account(db, acc["id"])
        if row is None:
            cur = db.execute("INSERT INTO users(account_id, username) VALUES(?,?)",
                             (acc["id"], acc["username"]))
            row = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        return row
    udid = (udid or "").strip()[:64]
    if not udid:
        return None
    row = db.execute("SELECT * FROM users WHERE account_id=0 AND udid=?", (udid,)).fetchone()
    if row is None:
        name = sanitize_text(username, 20) or "Player"
        cur = db.execute("INSERT INTO users(account_id, udid, username) VALUES(0,?,?)", (udid, name))
        row = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    return row


def authenticate(db, p: dict):
    """Validate accountID + (gjp2 | gjp | password). Returns the account row or None."""
    try:
        aid = int(p.get("accountID", "0") or 0)
    except ValueError:
        return None
    if aid <= 0:
        return None
    row = db.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if row is None or row["banned"]:
        return None
    import hmac
    if p.get("gjp2"):
        ok = bool(row["gjp2"]) and hmac.compare_digest(row["gjp2"], p["gjp2"].strip().lower())
    elif p.get("gjp"):
        try:
            ok = C.check_password(C.gjp_decode(p["gjp"]), row["pw_hash"])
        except Exception:
            ok = False
    elif p.get("password"):
        ok = C.check_password(p["password"], row["pw_hash"])
    else:
        ok = False
    return row if ok else None


# ---- levels ----------------------------------------------------------------

_DIFF = {1: (50, 1, 0), 2: (10, 0, 0), 3: (20, 0, 0), 4: (30, 0, 0), 5: (30, 0, 0),
         6: (40, 0, 0), 7: (40, 0, 0), 8: (50, 0, 0), 9: (50, 0, 0), 10: (50, 0, 1)}


def recompute_cp(db, user_id: int) -> None:
    r = db.execute(
        "SELECT SUM(stars>0) a, SUM(featured>0) b, SUM(epic>0) c FROM levels WHERE user_id=?",
        (user_id,)).fetchone()
    cp = int((r["a"] or 0) + (r["b"] or 0) + (r["c"] or 0))
    db.execute("UPDATE users SET creator_points=? WHERE id=?", (cp, user_id))


def rate_level(db, level_id: int, stars: int, featured: int = 0, epic: int = 0,
               demon_diff: int | None = None) -> bool:
    lvl = db.execute("SELECT * FROM levels WHERE id=?", (level_id,)).fetchone()
    if lvl is None:
        return False
    stars = max(0, min(10, int(stars)))
    if stars == 0:
        diff, auto, demon = 0, 0, 0
    else:
        diff, auto, demon = _DIFF[stars]
    if not demon:
        dd = 0
    elif demon_diff is not None:
        dd = int(demon_diff)
    else:
        # keep existing if already a demon, else classic Hard Demon (wire value 0)
        dd = int(lvl["demon_diff"]) if lvl["demon"] else 0
    db.execute(
        "UPDATE levels SET stars=?,difficulty=?,auto=?,demon=?,demon_diff=?,featured=?,epic=?,rate_date=? WHERE id=?",
        (stars, diff, auto, demon, dd, 1 if featured else 0, 1 if epic else 0,
         now() if stars else 0, level_id))
    recompute_cp(db, lvl["user_id"])
    return True


def delete_level(db, level_id: int) -> bool:
    lvl = db.execute("SELECT user_id FROM levels WHERE id=?", (level_id,)).fetchone()
    if lvl is None:
        return False
    db.execute("DELETE FROM levels WHERE id=?", (level_id,))
    db.execute("DELETE FROM comments WHERE level_id=?", (level_id,))
    db.execute("DELETE FROM level_scores WHERE level_id=?", (level_id,))
    db.execute("DELETE FROM daily WHERE level_id=?", (level_id,))
    recompute_cp(db, lvl["user_id"])
    return True


# ---- songs / daily ---------------------------------------------------------

def add_song(db, name: str, url: str, artist: str = "Unknown", size_mb: float = 0.0,
             song_id: int | None = None) -> int:
    """Insert a custom song. If song_id is given, use that id (must be free)."""
    name = sanitize_text(name, 60) or "Untitled"
    artist = sanitize_text(artist, 40) or "Unknown"
    size_mb = float(size_mb)
    if song_id is not None:
        song_id = int(song_id)
        if song_id <= 0:
            raise ValueError("song_id must be positive")
        if db.execute("SELECT 1 FROM songs WHERE id=?", (song_id,)).fetchone():
            raise ValueError(f"song id {song_id} already exists")
        db.execute("INSERT INTO songs(id,name,artist,size_mb,url) VALUES(?,?,?,?,?)",
                   (song_id, name, artist, size_mb, url))
        return song_id
    cur = db.execute("INSERT INTO songs(name,artist,size_mb,url) VALUES(?,?,?,?)",
                     (name, artist, size_mb, url))
    return cur.lastrowid


PERIOD = {0: 86400, 1: 604800}


def queue_daily(db, level_id: int, kind: int = 0, start_ts: int | None = None) -> bool:
    if db.execute("SELECT 1 FROM levels WHERE id=?", (level_id,)).fetchone() is None:
        return False
    if start_ts is None:
        last = db.execute("SELECT MAX(start_ts) m FROM daily WHERE type=?", (kind,)).fetchone()["m"]
        start_ts = now() if last is None else max(now(), last + PERIOD[kind])
    db.execute("INSERT INTO daily(level_id,type,start_ts) VALUES(?,?,?)", (level_id, kind, start_ts))
    return True


# ---- GMD / GMD2 import -----------------------------------------------------

def import_level_from_gmd(db, parsed: dict, account_id: int = 0, username: str = "Imported") -> int:
    """Insert a level from a parsed GMD dict. Returns new level id.

    If account_id > 0 the level is owned by that account's user row;
    otherwise a dedicated guest user named `username` is used/created.
    """
    from .db import now as _now
    t = _now()
    if account_id > 0:
        user = get_user_for_account(db, account_id)
        if user is None:
            acc = db.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
            if acc is None:
                raise ValueError(f"account {account_id} not found")
            user = get_or_create_user(db, acc, "", acc["username"])
    else:
        # guest importer user
        uname = sanitize_text(username or parsed.get("creator") or "Imported", 20) or "Imported"
        row = db.execute(
            "SELECT * FROM users WHERE account_id=0 AND username=? LIMIT 1", (uname,)).fetchone()
        if row is None:
            cur = db.execute(
                "INSERT INTO users(account_id, udid, username) VALUES(0,?,?)",
                (f"gmd-import-{uname}", uname))
            user = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        else:
            user = row

    name = sanitize_text(str(parsed.get("name") or "Imported"), 32) or "Imported"
    desc_raw = str(parsed.get("description") or "")
    # store description the way the game protocol expects (base64-ish safe chars)
    import re as _re
    desc = _re.sub(r"[^A-Za-z0-9_=\-+/]", "", desc_raw)[:500]

    level_string = str(parsed.get("level_string") or "")
    if len(level_string) < 2:
        raise ValueError("empty level string")

    fields = dict(
        name=name,
        description=desc,
        level_string=level_string,
        extra_string=sanitize_text(str(parsed.get("extra_string") or "0"), 4096) or "0",
        level_info="0",
        version=1,
        length=max(0, min(5, int(parsed.get("length") or 0))),
        audio_track=max(0, min(1000, int(parsed.get("audio_track") or 0))),
        song_id=max(0, min(10**9, int(parsed.get("song_id") or 0))),
        game_version=21,
        binary_version=0,
        objects=max(0, min(10**7, int(parsed.get("objects") or 0))),
        coins=max(0, min(3, int(parsed.get("coins") or 0))),
        requested_stars=max(0, min(10, int(parsed.get("requested_stars") or 0))),
        two_player=1 if int(parsed.get("two_player") or 0) else 0,
        original=0,
        password=sanitize_text(str(parsed.get("password") or "0"), 16) or "0",
        unlisted=0,
        ldm=0,
        wt=0,
        wt2=0,
    )
    cols = ",".join(fields) + ",user_id,upload_date,update_date"
    marks = ",".join("?" * (len(fields) + 3))
    cur = db.execute(
        f"INSERT INTO levels({cols}) VALUES({marks})",
        (*fields.values(), user["id"], t, t))
    return cur.lastrowid
