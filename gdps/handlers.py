"""Game protocol endpoints. Each handler takes (ctx, params) and returns the response text.

Endpoint names are normalised (lower-case, version digits stripped) so e.g.
getGJLevels19/20/21 and uploadGJLevel20/21 all hit the same handler.
"""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass

from . import crypto as C
from . import logic
from .db import now

ROUTES: dict = {}


@dataclass
class Ctx:
    cfg: object
    db: object
    ip: str


def route(*names):
    def deco(fn):
        for n in names:
            ROUTES[n.lower()] = fn
        return fn
    return deco


def normalise(endpoint: str) -> str:
    name = endpoint.rsplit("/", 1)[-1]
    if name.lower().endswith(".php"):
        name = name[:-4]
    return re.sub(r"\d+$", "", name).lower()


def I(p: dict, key: str, default: int = 0) -> int:
    try:
        return int(float(p.get(key, default)))
    except (TypeError, ValueError):
        return default


def clamp(v: int, hi: int = 10_000_000) -> int:
    return max(0, min(hi, v))


# ---------------------------------------------------------------- accounts ---

@route("registerGJAccount")
def register(ctx, p):
    if not ctx.cfg.get("open_registration"):
        return "-1"
    r = logic.create_account(ctx.db, p.get("userName", ""), p.get("password", ""),
                             p.get("email", ""), ctx.ip)
    return "1" if r > 0 else str(r)


@route("loginGJAccount")
def login(ctx, p):
    row = ctx.db.execute("SELECT * FROM accounts WHERE username=?", (p.get("userName", ""),)).fetchone()
    if row is None or not C.check_password(p.get("password", ""), row["pw_hash"]):
        return "-1"
    if row["banned"]:
        return "-12"
    user = logic.get_or_create_user(ctx.db, row, "", "")
    return f"{row['id']},{user['id']}"


@route("getAccountURL")
def account_url(ctx, p):
    return ctx.cfg.get("public_url").rstrip("/")


@route("updateGJAccSettings")
def acc_settings(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    ctx.db.execute(
        "UPDATE users SET msg_state=?, friend_state=?, comment_state=?, youtube=?, twitter=?, twitch=? "
        "WHERE account_id=?",
        (I(p, "mS"), I(p, "frS"), I(p, "cS"), logic.sanitize_text(p.get("yt", ""), 40),
         logic.sanitize_text(p.get("twitter", ""), 40), logic.sanitize_text(p.get("twitch", ""), 40),
         acc["id"]))
    return "1"


@route("requestUserAccess")
def user_access(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    return str(acc["is_mod"]) if acc is not None and acc["is_mod"] else "-1"


@route("backupGJAccountNew", "backupGJAccount")
def backup(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    data = p.get("saveData", "")
    if acc is None or not data:
        return "-1"
    ctx.db.execute("INSERT INTO cloud_saves(account_id,data,ts) VALUES(?,?,?) "
                   "ON CONFLICT(account_id) DO UPDATE SET data=excluded.data, ts=excluded.ts",
                   (acc["id"], data, now()))
    return "1"


@route("syncGJAccountNew", "syncGJAccount")
def sync(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    row = ctx.db.execute("SELECT data FROM cloud_saves WHERE account_id=?", (acc["id"],)).fetchone()
    return "-1" if row is None else row["data"] + ";21;30;a;a"


# ------------------------------------------------------------------- users ---

def _rank(db, stars: int) -> int:
    return db.execute("SELECT COUNT(*) c FROM users WHERE stars>? AND hidden_lb=0", (stars,)).fetchone()["c"] + 1


@route("updateGJUserScore")
def update_score(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if I(p, "accountID") > 0 and acc is None:
        return "-1"
    user = logic.get_or_create_user(ctx.db, acc, p.get("udid", ""), p.get("userName", ""))
    if user is None:
        return "-1"
    ctx.db.execute(
        "UPDATE users SET stars=?,demons=?,diamonds=?,moons=?,coins=?,user_coins=?,icon=?,color1=?,color2=?,"
        "icon_type=?,special=?,acc_icon=?,acc_ship=?,acc_ball=?,acc_bird=?,acc_dart=?,acc_robot=?,acc_glow=?,"
        "acc_spider=?,acc_explosion=?,acc_swing=?,acc_jetpack=?,last_played=? WHERE id=?",
        (clamp(I(p, "stars")), clamp(I(p, "demons")), clamp(I(p, "diamonds")), clamp(I(p, "moons")),
         clamp(I(p, "coins"), 1000), clamp(I(p, "userCoins"), 100000), clamp(I(p, "icon"), 1000),
         clamp(I(p, "color1"), 200), clamp(I(p, "color2"), 200), clamp(I(p, "iconType"), 20),
         clamp(I(p, "special"), 10), clamp(I(p, "accIcon"), 1000), clamp(I(p, "accShip"), 1000),
         clamp(I(p, "accBall"), 1000), clamp(I(p, "accBird"), 1000), clamp(I(p, "accDart"), 1000),
         clamp(I(p, "accRobot"), 1000), clamp(I(p, "accGlow"), 1000), clamp(I(p, "accSpider"), 1000),
         clamp(I(p, "accExplosion"), 1000), clamp(I(p, "accSwing"), 1000), clamp(I(p, "accJetpack"), 1000),
         now(), user["id"]))
    return str(user["id"])


@route("getGJUserInfo")
def user_info(ctx, p):
    target = I(p, "targetAccountID")
    u = ctx.db.execute("SELECT * FROM users WHERE account_id=?", (target,)).fetchone() if target else None
    if u is None:
        return "-1"
    acc = ctx.db.execute("SELECT is_mod FROM accounts WHERE id=?", (target,)).fetchone()
    return (f"1:{u['username']}:2:{u['id']}:13:{u['coins']}:17:{u['user_coins']}:10:{u['color1']}:11:{u['color2']}"
            f":3:{u['stars']}:46:{u['diamonds']}:52:{u['moons']}:4:{u['demons']}:8:{u['creator_points']}"
            f":18:{u['msg_state']}:19:{u['friend_state']}:50:{u['comment_state']}:20:{u['youtube']}"
            f":21:{u['acc_icon']}:22:{u['acc_ship']}:23:{u['acc_ball']}:24:{u['acc_bird']}:25:{u['acc_dart']}"
            f":26:{u['acc_robot']}:28:{u['acc_glow']}:43:{u['acc_spider']}:48:{u['acc_explosion']}"
            f":53:{u['acc_swing']}:54:{u['acc_jetpack']}:30:{_rank(ctx.db, u['stars'])}:16:{target}:31:0"
            f":44:{u['twitter']}:45:{u['twitch']}:49:{acc['is_mod'] if acc else 0}:29:1")


def _user_row(u, rank=None, short=False):
    base = (f"1:{u['username']}:2:{u['id']}:13:{u['coins']}:17:{u['user_coins']}")
    if rank is not None:
        base += f":6:{rank}"
    base += (f":9:{u['icon']}:10:{u['color1']}:11:{u['color2']}:14:{u['icon_type']}:15:{u['special']}"
             f":16:{u['account_id']}:3:{u['stars']}:8:{u['creator_points']}")
    if not short:
        base += f":46:{u['diamonds']}:4:{u['demons']}"
    return base


@route("getGJScores")
def scores(ctx, p):
    kind = p.get("type", "top")
    db = ctx.db
    if kind == "creators":
        rows = db.execute("SELECT * FROM users WHERE creator_points>0 AND hidden_lb=0 "
                          "ORDER BY creator_points DESC LIMIT 100").fetchall()
    elif kind == "friends":
        acc = logic.authenticate(db, p)
        rows = [logic.get_user_for_account(db, acc["id"])] if acc else []
    else:  # top / relative
        rows = db.execute("SELECT * FROM users WHERE stars>0 AND hidden_lb=0 "
                          "ORDER BY stars DESC, id ASC LIMIT 100").fetchall()
    if not rows:
        return "-1"
    return "|".join(_user_row(u, i + 1) for i, u in enumerate(rows)) + "|"


@route("getGJUsers")
def search_users(ctx, p):
    q = (p.get("str") or "").strip()
    page = max(0, I(p, "page"))
    if q.isdigit():
        where, args = "(id=? OR account_id=? OR username=? COLLATE NOCASE)", (int(q), int(q), q)
    else:
        where, args = "username LIKE ? ESCAPE '\\'", ("%" + re.sub(r"([%_\\])", r"\\\1", q) + "%",)
    total = ctx.db.execute(f"SELECT COUNT(*) c FROM users WHERE {where}", args).fetchone()["c"]
    rows = ctx.db.execute(f"SELECT * FROM users WHERE {where} ORDER BY stars DESC LIMIT 10 OFFSET ?",
                          args + (page * 10,)).fetchall()
    if not rows:
        return "-1"
    return "|".join(_user_row(u, short=True) + f":4:{u['demons']}" for u in rows) + f"#{total}:{page * 10}:10"


# ------------------------------------------------------------------ levels ---

def _level_entry(l):
    return (f"1:{l['id']}:2:{l['name']}:5:{l['version']}:6:{l['user_id']}:8:10:9:{l['difficulty']}"
            f":10:{l['downloads']}:12:{l['audio_track']}:13:{l['game_version']}:14:{l['likes']}"
            f":17:{l['demon']}:43:{l['demon_diff']}:25:{l['auto']}:18:{l['stars']}:19:{l['featured']}"
            f":42:{l['epic']}:45:{l['objects']}:3:{l['description']}:15:{l['length']}:30:{l['original']}"
            f":31:{l['two_player']}:37:{l['coins']}:38:{l['verified_coins']}:39:{l['requested_stars']}"
            f":46:{l['wt']}:47:{l['wt2']}:35:{l['song_id']}")


@route("uploadGJLevel")
def upload_level(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if I(p, "accountID") > 0 and acc is None:
        return "-1"
    user = logic.get_or_create_user(ctx.db, acc, p.get("udid", ""), p.get("userName", ""))
    level_string = p.get("levelString", "")
    if user is None or len(level_string) < 2:
        return "-1"
    name = logic.sanitize_text(p.get("levelName", ""), 32) or "Unnamed"
    desc = re.sub(r"[^A-Za-z0-9_=\-+/]", "", p.get("levelDesc", ""))[:500]
    fields = dict(
        name=name, description=desc, level_string=level_string,
        extra_string=logic.sanitize_text(p.get("extraString", "0"), 4096) or "0",
        level_info=logic.sanitize_text(p.get("levelInfo", "0"), 4096) or "0",
        version=max(1, I(p, "levelVersion", 1)), length=clamp(I(p, "levelLength"), 5),
        audio_track=clamp(I(p, "audioTrack"), 1000), song_id=clamp(I(p, "songID"), 10**9),
        game_version=clamp(I(p, "gameVersion", 21), 100), binary_version=clamp(I(p, "binaryVersion"), 1000),
        objects=clamp(I(p, "objects"), 10**7), coins=clamp(I(p, "coins"), 3),
        requested_stars=clamp(I(p, "requestedStars"), 10), two_player=1 if I(p, "twoPlayer") else 0,
        original=clamp(I(p, "original"), 10**9), password=logic.sanitize_text(p.get("password", "0"), 16) or "0",
        unlisted=1 if I(p, "unlisted") else 0, ldm=1 if I(p, "ldm") else 0,
        wt=clamp(I(p, "wt")), wt2=clamp(I(p, "wt2")),
    )
    lid = I(p, "levelID")
    t = now()
    if lid > 0:
        row = ctx.db.execute("SELECT user_id FROM levels WHERE id=?", (lid,)).fetchone()
        if row is not None:
            if row["user_id"] != user["id"]:
                return "-1"
            sets = ",".join(f"{k}=?" for k in fields)
            ctx.db.execute(f"UPDATE levels SET {sets}, update_date=? WHERE id=?",
                           (*fields.values(), t, lid))
            return str(lid)
    cols = ",".join(fields) + ",user_id,upload_date,update_date"
    marks = ",".join("?" * (len(fields) + 3))
    cur = ctx.db.execute(f"INSERT INTO levels({cols}) VALUES({marks})",
                         (*fields.values(), user["id"], t, t))
    return str(cur.lastrowid)


def _resolve_special(db, level_id: int):
    """-1 = daily, -2 = weekly."""
    if level_id in (-1, -2):
        kind = 0 if level_id == -1 else 1
        row = db.execute("SELECT * FROM daily WHERE type=? AND start_ts<=? ORDER BY start_ts DESC LIMIT 1",
                         (kind, now())).fetchone()
        return (row["level_id"], row["id"] + (100000 if kind else 0)) if row else (0, 0)
    return level_id, 0


@route("downloadGJLevel")
def download_level(ctx, p):
    lid, feature_id = _resolve_special(ctx.db, I(p, "levelID"))
    l = ctx.db.execute("SELECT * FROM levels WHERE id=?", (lid,)).fetchone() if lid > 0 else None
    if l is None:
        return "-1"
    who = ctx.ip or "?"
    if ctx.db.execute("INSERT OR IGNORE INTO actions(kind,item,who) VALUES('dl',?,?)", (lid, who)).rowcount:
        ctx.db.execute("UPDATE levels SET downloads=downloads+1 WHERE id=?", (lid,))
        l = ctx.db.execute("SELECT * FROM levels WHERE id=?", (lid,)).fetchone()
    gv = I(p, "gameVersion", 21)
    pw = l["password"]
    xor_pass = pw
    if gv > 19:
        xor_pass = "0" if pw in ("0", "") else C.level_pass_encode(pw)
    body = (f"1:{l['id']}:2:{l['name']}:3:{l['description']}:4:{l['level_string']}:5:{l['version']}"
            f":6:{l['user_id']}:8:10:9:{l['difficulty']}:10:{l['downloads']}:11:1:12:{l['audio_track']}"
            f":13:{l['game_version']}:14:{l['likes']}:17:{l['demon']}:43:{l['demon_diff']}:25:{l['auto']}"
            f":18:{l['stars']}:19:{l['featured']}:42:{l['epic']}:45:{l['objects']}:15:{l['length']}"
            f":30:{l['original']}:31:{l['two_player']}:28:{C.time_ago(l['upload_date'])}"
            f":29:{C.time_ago(l['update_date'])}:35:{l['song_id']}:36:{l['extra_string']}:37:{l['coins']}"
            f":38:{l['verified_coins']}:39:{l['requested_stars']}:46:{l['wt']}:47:{l['wt2']}:40:{l['ldm']}"
            f":27:{xor_pass}")
    some = f"{l['user_id']},{l['stars']},{l['demon']},{l['id']},{l['verified_coins']},{l['featured']},{pw},{feature_id}"
    return f"{body}#{C.gen_solo(l['level_string'])}#{C.gen_solo2(some)}"


def _song_entry(s):
    return (f"1~|~{s['id']}~|~2~|~{s['name']}~|~3~|~{s['artist_id']}~|~4~|~{s['artist']}~|~5~|~{s['size_mb']:.2f}"
            f"~|~6~|~~|~10~|~{urllib.parse.quote(s['url'], safe='')}~|~7~|~~|~8~|~1")


@route("getGJLevels")
def get_levels(ctx, p):
    db = ctx.db
    where, args = ["l.unlisted=0"], []
    kind = I(p, "type")
    q = (p.get("str") or "").strip()
    order = "l.likes DESC, l.id DESC"

    diff = p.get("diff", "-")
    if diff not in ("-", ""):
        if diff == "-1":
            where.append("l.difficulty=0 AND l.stars=0")
        elif diff == "-3":
            where.append("l.auto=1")
        elif diff == "-2":
            where.append("l.demon=1")
            df = I(p, "demonFilter")
            if df in (1, 2, 3, 4, 5):
                where.append("l.demon_diff=?")
                args.append({1: 3, 2: 4, 3: 0, 4: 5, 5: 6}[df])
        else:
            ds = [int(x) * 10 for x in diff.split(",") if x.strip().lstrip("-").isdigit() and 1 <= int(x) <= 5]
            if ds:
                where.append(f"l.demon=0 AND l.auto=0 AND l.difficulty IN ({','.join('?' * len(ds))})")
                args += ds
    ln = p.get("len", "-")
    if ln not in ("-", ""):
        ls = [int(x) for x in ln.split(",") if x.strip().isdigit()]
        if ls:
            where.append(f"l.length IN ({','.join('?' * len(ls))})")
            args += ls
    if I(p, "featured"):
        where.append("l.featured>0")
    if I(p, "epic"):
        where.append("l.epic>0")
    if I(p, "original"):
        where.append("l.original=0")
    if I(p, "twoPlayer"):
        where.append("l.two_player=1")
    if I(p, "coins"):
        where.append("l.coins>0 AND l.verified_coins=1")
    if I(p, "star"):
        where.append("l.stars>0")
    if I(p, "noStar"):
        where.append("l.stars=0")
    if I(p, "customSong") and I(p, "song"):
        where.append("l.song_id=?")
        args.append(I(p, "song"))

    if kind == 0 and q:
        if q.isdigit():
            where.append("l.id=?")
            args.append(int(q))
        else:
            where.append("l.name LIKE ? ESCAPE '\\'")
            args.append("%" + re.sub(r"([%_\\])", r"\\\1", q) + "%")
    elif kind == 1:
        order = "l.downloads DESC"
    elif kind == 2:
        order = "l.likes DESC"
    elif kind == 3:
        where.append("l.upload_date > ?")
        args.append(now() - 7 * 86400)
        order = "l.likes DESC"
    elif kind == 4:
        order = "l.upload_date DESC"
    elif kind == 5:
        where.remove("l.unlisted=0")
        where.append("l.user_id=?")
        args.append(I(p, "str"))
        acc = logic.authenticate(db, p)
        me = logic.get_user_for_account(db, acc["id"]) if acc else None
        if not (me and me["id"] == I(p, "str")):
            where.append("l.unlisted=0")
        order = "l.upload_date DESC"
    elif kind == 6 or kind == 17:
        where.append("l.featured>0")
        order = "l.rate_date DESC"
    elif kind == 7:
        where.append("l.objects>4000")
        order = "l.upload_date DESC"
    elif kind in (11,):
        where.append("l.stars>0")
        order = "l.rate_date DESC"
    elif kind in (13, 16):
        where.append("l.epic>0")
        order = "l.rate_date DESC"
    elif kind == 10:
        ids = [int(x) for x in q.split(",") if x.isdigit()][:50]
        if not ids:
            return "-1"
        where.append(f"l.id IN ({','.join('?' * len(ids))})")
        args += ids
    else:
        order = "l.upload_date DESC"

    clause = " AND ".join(where)
    page = max(0, I(p, "page"))
    total = db.execute(f"SELECT COUNT(*) c FROM levels l WHERE {clause}", args).fetchone()["c"]
    rows = db.execute(f"SELECT l.* FROM levels l WHERE {clause} ORDER BY {order} LIMIT 10 OFFSET ?",
                      args + [page * 10]).fetchall()
    if not rows:
        return "-1"

    entries = "|".join(_level_entry(l) for l in rows)
    uids = sorted({l["user_id"] for l in rows})
    creators = []
    for u in db.execute(f"SELECT id,username,account_id FROM users WHERE id IN ({','.join('?' * len(uids))})", uids):
        creators.append(f"{u['id']}:{u['username']}:{u['account_id']}")
    sids = sorted({l["song_id"] for l in rows if l["song_id"]})
    songs = []
    if sids:
        songs = [_song_entry(s) for s in
                 db.execute(f"SELECT * FROM songs WHERE id IN ({','.join('?' * len(sids))})", sids)]
    h = C.gen_multi((l["id"], l["stars"], l["verified_coins"]) for l in rows)
    return f"{entries}#{'|'.join(creators)}#{'~:~'.join(songs)}#{total}:{page * 10}:10#{h}"


@route("deleteGJLevelUser")
def delete_level_user(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    user = logic.get_user_for_account(ctx.db, acc["id"])
    l = ctx.db.execute("SELECT user_id FROM levels WHERE id=?", (I(p, "levelID"),)).fetchone()
    if l is None or (l["user_id"] != user["id"] and not acc["is_mod"] == 2):
        return "-1"
    return "1" if logic.delete_level(ctx.db, I(p, "levelID")) else "-1"


@route("updateGJDesc")
def update_desc(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    user = logic.get_user_for_account(ctx.db, acc["id"])
    desc = re.sub(r"[^A-Za-z0-9_=\-+/]", "", p.get("levelDesc", ""))[:500]
    n = ctx.db.execute("UPDATE levels SET description=? WHERE id=? AND user_id=?",
                       (desc, I(p, "levelID"), user["id"])).rowcount
    return "1" if n else "-1"


@route("reportGJLevel")
def report(ctx, p):
    lid = I(p, "levelID")
    if ctx.db.execute("INSERT OR IGNORE INTO actions(kind,item,who) VALUES('rep',?,?)", (lid, ctx.ip or "?")).rowcount:
        ctx.db.execute("UPDATE levels SET reports=reports+1 WHERE id=?", (lid,))
    return "1"


@route("rateGJStars", "suggestGJStars")
def rate(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None or not acc["is_mod"]:
        return "-1"
    feat = I(p, "feature")
    ok = logic.rate_level(ctx.db, I(p, "levelID"), I(p, "stars"), featured=feat >= 1, epic=feat >= 2)
    return "1" if ok else "-1"


@route("rateGJDemon")
def rate_demon(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None or not acc["is_mod"]:
        return "-1"
    dd = {1: 3, 2: 4, 3: 0, 4: 5, 5: 6}.get(I(p, "rating"))
    if dd is None:
        return "-1"
    n = ctx.db.execute("UPDATE levels SET demon_diff=? WHERE id=? AND demon=1", (dd, I(p, "levelID"))).rowcount
    return str(I(p, "levelID")) if n else "-1"


# ------------------------------------------------------------- likes etc. ---

@route("likeGJItem")
def like(ctx, p):
    t, item = I(p, "type", 1), I(p, "itemID")
    table = {1: "levels", 2: "comments", 3: "acc_comments"}.get(t)
    if table is None:
        return "-1"
    acc = logic.authenticate(ctx.db, p)
    who = f"a{acc['id']}" if acc else (ctx.ip or "?")
    if not ctx.db.execute("INSERT OR IGNORE INTO actions(kind,item,who) VALUES(?,?,?)",
                          (f"like{t}", item, who)).rowcount:
        return "-1"
    delta = 1 if I(p, "like", 1) else -1
    ctx.db.execute(f"UPDATE {table} SET likes=likes+? WHERE id=?", (delta, item))
    return "1"


# ---------------------------------------------------------------- comments ---

@route("uploadGJComment")
def upload_comment(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    comment = re.sub(r"[^A-Za-z0-9_=\-+/]", "", p.get("comment", ""))[:600]
    lid = I(p, "levelID")
    if not comment or ctx.db.execute("SELECT 1 FROM levels WHERE id=?", (lid,)).fetchone() is None:
        return "-1"
    user = logic.get_user_for_account(ctx.db, acc["id"])
    ctx.db.execute("INSERT INTO comments(level_id,user_id,account_id,comment,percent,ts) VALUES(?,?,?,?,?,?)",
                   (lid, user["id"], acc["id"], comment, clamp(I(p, "percent"), 100), now()))
    return "1"


@route("getGJComments")
def get_comments(ctx, p):
    lid, page, mode = I(p, "levelID"), max(0, I(p, "page")), I(p, "mode")
    count = min(max(I(p, "count", 10), 1), 40)
    order = "c.likes DESC, c.id DESC" if mode else "c.id DESC"
    total = ctx.db.execute("SELECT COUNT(*) c FROM comments WHERE level_id=?", (lid,)).fetchone()["c"]
    rows = ctx.db.execute(
        f"SELECT c.*, u.username, u.icon, u.color1, u.color2, u.icon_type, u.special, u.account_id AS uacc "
        f"FROM comments c JOIN users u ON u.id=c.user_id WHERE c.level_id=? ORDER BY {order} LIMIT ? OFFSET ?",
        (lid, count, page * count)).fetchall()
    if not rows:
        return "-2"
    out = []
    for c in rows:
        out.append(f"2~{c['comment']}~3~{c['user_id']}~4~{c['likes']}~5~0~7~0~9~{C.time_ago(c['ts'])}"
                   f"~6~{c['id']}~10~{c['percent']}:1~{c['username']}~9~{c['icon']}~10~{c['color1']}"
                   f"~11~{c['color2']}~14~{c['icon_type']}~15~{c['special']}~16~{c['uacc']}")
    return "|".join(out) + f"#{total}:{page * count}:{count}"


@route("deleteGJComment")
def delete_comment(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    cid = I(p, "commentID")
    q = "DELETE FROM comments WHERE id=?" + ("" if acc["is_mod"] else " AND account_id=?")
    args = (cid,) if acc["is_mod"] else (cid, acc["id"])
    return "1" if ctx.db.execute(q, args).rowcount else "-1"


@route("uploadGJAccComment")
def upload_acc_comment(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    comment = re.sub(r"[^A-Za-z0-9_=\-+/]", "", p.get("comment", ""))[:600]
    if acc is None or not comment:
        return "-1"
    user = logic.get_user_for_account(ctx.db, acc["id"])
    ctx.db.execute("INSERT INTO acc_comments(account_id,user_id,comment,ts) VALUES(?,?,?,?)",
                   (acc["id"], user["id"], comment, now()))
    return "1"


@route("getGJAccountComments")
def get_acc_comments(ctx, p):
    target, page = I(p, "accountID"), max(0, I(p, "page"))
    total = ctx.db.execute("SELECT COUNT(*) c FROM acc_comments WHERE account_id=?", (target,)).fetchone()["c"]
    rows = ctx.db.execute("SELECT * FROM acc_comments WHERE account_id=? ORDER BY id DESC LIMIT 10 OFFSET ?",
                          (target, page * 10)).fetchall()
    if not rows:
        return "-2"
    return "|".join(f"2~{c['comment']}~3~{c['user_id']}~4~{c['likes']}~5~0~7~0~9~{C.time_ago(c['ts'])}~6~{c['id']}"
                    for c in rows) + f"#{total}:{page * 10}:10"


@route("deleteGJAccComment")
def delete_acc_comment(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if acc is None:
        return "-1"
    cid = I(p, "commentID")
    n = ctx.db.execute("DELETE FROM acc_comments WHERE id=? AND (account_id=? OR ?)",
                       (cid, acc["id"], 1 if acc["is_mod"] else 0)).rowcount
    return "1" if n else "-1"


# ----------------------------------------------------------- level scores ---

@route("getGJLevelScores")
def level_scores(ctx, p):
    lid = I(p, "levelID")
    acc = logic.authenticate(ctx.db, p)
    if acc is not None and p.get("percent") not in (None, ""):
        user = logic.get_user_for_account(ctx.db, acc["id"])
        ctx.db.execute(
            "INSERT INTO level_scores(level_id,account_id,user_id,percent,coins,ts) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(level_id,account_id) DO UPDATE SET "
            "percent=MAX(percent,excluded.percent), coins=MAX(coins,excluded.coins), ts=excluded.ts",
            (lid, acc["id"], user["id"], clamp(I(p, "percent"), 100), clamp(I(p, "coins"), 3), now()))
    rows = ctx.db.execute(
        "SELECT s.*, u.username, u.icon, u.color1, u.color2, u.icon_type, u.special FROM level_scores s "
        "JOIN users u ON u.id=s.user_id WHERE s.level_id=? ORDER BY s.percent DESC, s.ts ASC LIMIT 50",
        (lid,)).fetchall()
    if not rows:
        return "-1"
    return "|".join(
        f"1:{r['username']}:2:{r['user_id']}:9:{r['icon']}:10:{r['color1']}:11:{r['color2']}:14:{r['icon_type']}"
        f":15:{r['special']}:16:{r['account_id']}:3:{r['percent']}:6:{i + 1}:13:{r['coins']}:42:{C.time_ago(r['ts'])}"
        for i, r in enumerate(rows)) + "|"


# ------------------------------------------------------------ songs / daily ---

@route("getGJSongInfo")
def song_info(ctx, p):
    s = ctx.db.execute("SELECT * FROM songs WHERE id=?", (I(p, "songID"),)).fetchone()
    return "-1" if s is None else _song_entry(s)


@route("getGJDailyLevel")
def daily(ctx, p):
    kind = 1 if I(p, "type") == 1 else 0
    row = ctx.db.execute("SELECT * FROM daily WHERE type=? AND start_ts<=? ORDER BY start_ts DESC LIMIT 1",
                         (kind, now())).fetchone()
    if row is None:
        return "-1"
    left = max(1, row["start_ts"] + logic.PERIOD[kind] - now())
    return f"{row['id'] + (100000 if kind else 0)}|{left}"


# ------------------------------------------------------ map packs & gauntlets ---

@route("getGJMapPacks")
def get_map_packs(ctx, p):
    page = max(0, I(p, "page"))
    per = 10
    total = ctx.db.execute("SELECT COUNT(*) AS c FROM mappacks").fetchone()["c"]
    rows = ctx.db.execute(
        "SELECT * FROM mappacks ORDER BY id ASC LIMIT ? OFFSET ?",
        (per, page * per)).fetchall()
    parts = []
    hash_rows = []
    for r in rows:
        colors2 = r["colors2"] if r["colors2"] and r["colors2"] != "none" else r["rgbcolors"]
        parts.append(
            f"1:{r['id']}:2:{r['name']}:3:{r['levels']}:4:{r['stars']}"
            f":5:{r['coins']}:6:{r['difficulty']}:7:{r['rgbcolors']}:8:{colors2}")
        hash_rows.append((r["id"], r["stars"], r["coins"]))
    body = "|".join(parts)
    return f"{body}#{total}:{page * per}:{per}#{C.gen_pack(hash_rows)}"


@route("getGJGauntlets")
def get_gauntlets(ctx, p):
    rows = ctx.db.execute(
        "SELECT * FROM gauntlets WHERE level5 != 0 ORDER BY id ASC").fetchall()
    parts = []
    hash_acc = ""
    for r in rows:
        lvls = f"{r['level1']},{r['level2']},{r['level3']},{r['level4']},{r['level5']}"
        parts.append(f"1:{r['id']}:3:{lvls}")
        hash_acc += f"{r['id']}{lvls}"
    body = "|".join(parts)
    return f"{body}#{C.gen_solo2(hash_acc)}"



# ------------------------------------------------------ friends & blocks ---

def _are_friends(db, a: int, b: int) -> bool:
    return db.execute(
        "SELECT 1 FROM friendships WHERE (person1=? AND person2=?) OR (person1=? AND person2=?)",
        (a, b, b, a)).fetchone() is not None


def _is_blocked(db, blocker: int, blocked: int) -> bool:
    return db.execute(
        "SELECT 1 FROM blocks WHERE person1=? AND person2=?", (blocker, blocked)).fetchone() is not None


@route("uploadFriendRequest")
def upload_friend_request(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    to_id = I(p, "toAccountID")
    if to_id <= 0 or to_id == acc["id"]:
        return "-1"
    if _is_blocked(ctx.db, to_id, acc["id"]):
        return "-1"
    target = ctx.db.execute("SELECT * FROM users WHERE account_id=?", (to_id,)).fetchone()
    if target is None:
        return "-1"
    if target["friend_state"] == 1:  # friends only / closed
        return "-1"
    exists = ctx.db.execute(
        "SELECT 1 FROM friendreqs WHERE (from_account=? AND to_account=?) OR (from_account=? AND to_account=?)",
        (acc["id"], to_id, to_id, acc["id"])).fetchone()
    if exists or _are_friends(ctx.db, acc["id"], to_id):
        return "-1"
    comment = (p.get("comment") or "")[:1000]
    ctx.db.execute(
        "INSERT INTO friendreqs(from_account,to_account,comment,ts) VALUES(?,?,?,?)",
        (acc["id"], to_id, comment, now()))
    return "1"


@route("getGJFriendRequests")
def get_friend_requests(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    get_sent = I(p, "getSent") == 1
    if get_sent:
        rows = ctx.db.execute(
            "SELECT * FROM friendreqs WHERE from_account=? ORDER BY id DESC LIMIT 50",
            (acc["id"],)).fetchall()
    else:
        rows = ctx.db.execute(
            "SELECT * FROM friendreqs WHERE to_account=? ORDER BY id DESC LIMIT 50",
            (acc["id"],)).fetchall()
    if not rows:
        return "-2"
    parts = []
    for r in rows:
        other = r["to_account"] if get_sent else r["from_account"]
        u = ctx.db.execute("SELECT * FROM users WHERE account_id=?", (other,)).fetchone()
        if not u:
            continue
        # 1:reqID:2:toAccountID:3:fromAccountID:4:comment:7:age:9:isNew  (simplified)
        age = max(0, now() - r["ts"])
        parts.append(
            f"1:{r['id']}:2:{r['to_account']}:3:{r['from_account']}:4:{r['comment']}"
            f":7:{age}:9:{r['is_new']}:16:{u['account_id']}:32:{u['username']}")
    return "|".join(parts) if parts else "-2"


@route("readGJFriendRequest")
def read_friend_request(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    req_id = I(p, "requestID")
    ctx.db.execute("UPDATE friendreqs SET is_new=0 WHERE id=? AND to_account=?", (req_id, acc["id"]))
    return "1"


@route("acceptGJFriendRequest")
def accept_friend_request(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    req_id = I(p, "requestID")
    row = ctx.db.execute("SELECT * FROM friendreqs WHERE id=? AND to_account=?",
                         (req_id, acc["id"])).fetchone()
    if not row:
        return "-1"
    a, b = row["from_account"], row["to_account"]
    if not _are_friends(ctx.db, a, b):
        p1, p2 = (a, b) if a < b else (b, a)
        ctx.db.execute("INSERT OR IGNORE INTO friendships(person1,person2) VALUES(?,?)", (p1, p2))
    ctx.db.execute("DELETE FROM friendreqs WHERE id=?", (req_id,))
    # also clear reverse request if any
    ctx.db.execute(
        "DELETE FROM friendreqs WHERE (from_account=? AND to_account=?) OR (from_account=? AND to_account=?)",
        (a, b, b, a))
    return "1"


@route("deleteGJFriendRequests")
def delete_friend_requests(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    target = I(p, "targetAccountID") or I(p, "accountID")
    # delete requests involving target
    ctx.db.execute(
        "DELETE FROM friendreqs WHERE (from_account=? AND to_account=?) OR (from_account=? AND to_account=?)",
        (acc["id"], target, target, acc["id"]))
    return "1"


@route("removeGJFriend")
def remove_friend(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    target = I(p, "targetAccountID")
    ctx.db.execute(
        "DELETE FROM friendships WHERE (person1=? AND person2=?) OR (person1=? AND person2=?)",
        (acc["id"], target, target, acc["id"]))
    return "1"


@route("getGJUserList")
def get_user_list(ctx, p):
    """type 0 = friends, type 1 = blocked."""
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    kind = I(p, "type")
    if kind == 1:
        rows = ctx.db.execute("SELECT person2 AS oid FROM blocks WHERE person1=?", (acc["id"],)).fetchall()
    else:
        rows = ctx.db.execute(
            "SELECT CASE WHEN person1=? THEN person2 ELSE person1 END AS oid FROM friendships "
            "WHERE person1=? OR person2=?", (acc["id"], acc["id"], acc["id"])).fetchall()
    if not rows:
        return "-2"
    parts = []
    for r in rows:
        u = ctx.db.execute("SELECT * FROM users WHERE account_id=?", (r["oid"],)).fetchone()
        if not u:
            continue
        parts.append(
            f"1:{u['username']}:2:{u['id']}:9:{u['icon']}:10:{u['color1']}:11:{u['color2']}"
            f":14:{u['icon_type']}:15:{u['special']}:16:{u['account_id']}:17:{u['stars']}")
    return "|".join(parts) if parts else "-2"


@route("blockGJUser")
def block_user(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    target = I(p, "targetAccountID")
    if target <= 0 or target == acc["id"]:
        return "-1"
    ctx.db.execute("INSERT OR IGNORE INTO blocks(person1,person2) VALUES(?,?)", (acc["id"], target))
    ctx.db.execute(
        "DELETE FROM friendships WHERE (person1=? AND person2=?) OR (person1=? AND person2=?)",
        (acc["id"], target, target, acc["id"]))
    ctx.db.execute(
        "DELETE FROM friendreqs WHERE (from_account=? AND to_account=?) OR (from_account=? AND to_account=?)",
        (acc["id"], target, target, acc["id"]))
    return "1"


@route("unblockGJUser")
def unblock_user(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    target = I(p, "targetAccountID")
    ctx.db.execute("DELETE FROM blocks WHERE person1=? AND person2=?", (acc["id"], target))
    return "1"


# ------------------------------------------------------ private messages ---

@route("uploadGJMessage")
def upload_message(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    to_id = I(p, "toAccountID")
    if to_id <= 0 or to_id == acc["id"]:
        return "-1"
    if _is_blocked(ctx.db, to_id, acc["id"]):
        return "-1"
    target = ctx.db.execute("SELECT * FROM users WHERE account_id=?", (to_id,)).fetchone()
    if not target:
        return "-1"
    # msg_state: 0=all, 1=friends, 2=none
    if target["msg_state"] == 2:
        return "-1"
    if target["msg_state"] == 1 and not _are_friends(ctx.db, acc["id"], to_id):
        return "-1"
    subject = (p.get("subject") or "")[:200]
    body = (p.get("body") or "")[:10000]
    ctx.db.execute(
        "INSERT INTO messages(from_account,to_account,subject,body,ts) VALUES(?,?,?,?,?)",
        (acc["id"], to_id, subject, body, now()))
    return "1"


@route("getGJMessages")
def get_messages(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    get_sent = I(p, "getSent") == 1
    page = max(0, I(p, "page"))
    if get_sent:
        total = ctx.db.execute("SELECT COUNT(*) c FROM messages WHERE from_account=?",
                               (acc["id"],)).fetchone()["c"]
        rows = ctx.db.execute(
            "SELECT * FROM messages WHERE from_account=? ORDER BY id DESC LIMIT 10 OFFSET ?",
            (acc["id"], page * 10)).fetchall()
    else:
        total = ctx.db.execute("SELECT COUNT(*) c FROM messages WHERE to_account=?",
                               (acc["id"],)).fetchone()["c"]
        rows = ctx.db.execute(
            "SELECT * FROM messages WHERE to_account=? ORDER BY id DESC LIMIT 10 OFFSET ?",
            (acc["id"], page * 10)).fetchall()
    if not rows:
        return "-2"
    parts = []
    for r in rows:
        other = r["to_account"] if get_sent else r["from_account"]
        u = ctx.db.execute("SELECT username FROM users WHERE account_id=?", (other,)).fetchone()
        name = u["username"] if u else "?"
        age = max(0, now() - r["ts"])
        parts.append(
            f"1:{r['id']}:2:{r['from_account']}:3:{r['to_account']}:4:{r['subject']}"
            f":5:{r['body']}:6:{name}:7:{age}:8:{r['is_new']}:9:{1 if get_sent else 0}")
    return f"{'|'.join(parts)}#{total}:{page * 10}:10"


@route("downloadGJMessage")
def download_message(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    mid = I(p, "messageID")
    r = ctx.db.execute(
        "SELECT * FROM messages WHERE id=? AND (from_account=? OR to_account=?)",
        (mid, acc["id"], acc["id"])).fetchone()
    if not r:
        return "-1"
    if r["to_account"] == acc["id"]:
        ctx.db.execute("UPDATE messages SET is_new=0 WHERE id=?", (mid,))
    other = r["from_account"] if r["to_account"] == acc["id"] else r["to_account"]
    u = ctx.db.execute("SELECT username FROM users WHERE account_id=?", (other,)).fetchone()
    name = u["username"] if u else "?"
    age = max(0, now() - r["ts"])
    return (f"1:{r['id']}:2:{r['from_account']}:3:{r['to_account']}:4:{r['subject']}"
            f":5:{r['body']}:6:{name}:7:{age}:8:0:9:{1 if r['from_account']==acc['id'] else 0}")


@route("deleteGJMessages")
def delete_messages(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    # messages can be a single id or comma-separated
    raw = (p.get("messages") or p.get("messageID") or "").strip()
    if not raw:
        return "-1"
    ids = []
    for part in raw.split(","):
        try:
            ids.append(int(part))
        except ValueError:
            pass
    for mid in ids:
        ctx.db.execute(
            "DELETE FROM messages WHERE id=? AND (from_account=? OR to_account=?)",
            (mid, acc["id"], acc["id"]))
    return "1"


# ------------------------------------------------------ chests / quests ---

CHEST1_WAIT = 3600 * 4   # 4 hours
CHEST2_WAIT = 3600 * 24  # 24 hours


@route("getGJRewards")
def get_rewards(ctx, p):
    """Daily/small chests. rewardType 0=check, 1=small, 2=large."""
    import random
    acc = logic.authenticate(ctx.db, p)
    # also allow udid-only for non-registered
    user = None
    if acc:
        user = logic.get_user_for_account(ctx.db, acc["id"])
    if user is None:
        udid = p.get("udid") or ""
        if udid:
            user = ctx.db.execute("SELECT * FROM users WHERE udid=?", (udid,)).fetchone()
    if user is None:
        return "-1"

    reward_type = I(p, "rewardType")
    t = now()
    c1_left = max(0, CHEST1_WAIT - (t - (user["chest1_time"] or 0)))
    c2_left = max(0, CHEST2_WAIT - (t - (user["chest2_time"] or 0)))
    c1_count = user["chest1_count"] or 0
    c2_count = user["chest2_count"] or 0

    def stuff():
        # orbs,diamonds,item,keys
        return f"{random.randint(20,100)},{random.randint(1,5)},{random.randint(1,6)},{random.randint(0,2)}"

    c1_stuff = stuff()
    c2_stuff = stuff()

    if reward_type == 1:
        if c1_left > 0:
            return "-1"
        c1_count += 1
        ctx.db.execute("UPDATE users SET chest1_count=?, chest1_time=? WHERE id=?",
                       (c1_count, t, user["id"]))
        c1_left = CHEST1_WAIT
    elif reward_type == 2:
        if c2_left > 0:
            return "-1"
        c2_count += 1
        ctx.db.execute("UPDATE users SET chest2_count=?, chest2_time=? WHERE id=?",
                       (c2_count, t, user["id"]))
        c2_left = CHEST2_WAIT

    chk = (p.get("chk") or "")[5:]  # strip prefix
    udid = p.get("udid") or ""
    aid = acc["id"] if acc else 0
    # build response string then XOR+b64 like official
    raw = (f"1:{user['id']}:{chk}:{udid}:{aid}:{c1_left}:{c1_stuff}:{c1_count}"
           f":{c2_left}:{c2_stuff}:{c2_count}:{reward_type}")
    encoded = C.b64u_encode(C.xor_cipher(raw, 59182))
    # genSolo4 uses salt pC26fpYaQCtg
    import hashlib
    h = hashlib.sha1((encoded + "pC26fpYaQCtg").encode()).hexdigest()
    return f"SaKuJ{encoded}|{h}"


@route("getGJChallenges")
def get_challenges(ctx, p):
    """Return up to 3 quests. Simple static/rotating quests from the quests table."""
    import time as _time
    rows = ctx.db.execute("SELECT * FROM quests ORDER BY id ASC LIMIT 3").fetchall()
    if not rows:
        # default quests if table empty
        rows = [
            {"id": 1, "type": 1, "amount": 100, "reward": 10, "name": "Collect Orbs"},
            {"id": 2, "type": 3, "amount": 5, "reward": 15, "name": "Get Stars"},
            {"id": 3, "type": 2, "amount": 2, "reward": 20, "name": "User Coins"},
        ]
    # time left until next day
    left = 86400 - (now() % 86400)
    parts = []
    for i, r in enumerate(rows[:3]):
        # type,amount,reward,name  (quest id is derived)
        parts.append(f"{r['type']},{r['amount']},{r['reward']},{r['name']}")
    # official-ish format: timeleft:quest1:quest2:quest3 then hash
    body = f"{left}:" + ":".join(parts)
    return f"{body}#{C.gen_solo2(body)}"


# ------------------------------------------------------ level lists ---

@route("getGJLevelLists")
def get_level_lists(ctx, p):
    page = max(0, I(p, "page"))
    per = 10
    # type 0 = most downloaded, 1 = most liked, etc. Keep simple.
    total = ctx.db.execute(
        "SELECT COUNT(*) c FROM lists WHERE unlisted=0").fetchone()["c"]
    rows = ctx.db.execute(
        "SELECT * FROM lists WHERE unlisted=0 ORDER BY downloads DESC LIMIT ? OFFSET ?",
        (per, page * per)).fetchall()
    if not rows:
        return "-1"
    parts = []
    for r in rows:
        u = ctx.db.execute("SELECT username FROM users WHERE account_id=?",
                           (r["account_id"],)).fetchone()
        uname = u["username"] if u else "?"
        parts.append(
            f"1:{r['id']}:2:{r['name']}:3:{r['description']}:5:{r['version']}"
            f":7:{r['downloads']}:10:{r['likes']}:14:{r['difficulty']}:19:{r['featured']}"
            f":28:{r['upload_date']}:29:{r['update_date']}:49:{r['account_id']}"
            f":50:{uname}:51:{r['levels']}:55:{r['stars']}")
    return f"{'|'.join(parts)}#{total}:{page * per}:{per}"


@route("uploadGJLevelList")
def upload_level_list(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    name = (p.get("listName") or "List")[:100]
    desc = (p.get("listDesc") or "")[:500]
    levels = (p.get("listLevels") or p.get("levels") or "")[:2000]
    difficulty = I(p, "difficulty")
    unlisted = 1 if I(p, "unlisted") else 0
    list_id = I(p, "listID")
    t = now()
    if list_id > 0:
        row = ctx.db.execute("SELECT * FROM lists WHERE id=? AND account_id=?",
                             (list_id, acc["id"])).fetchone()
        if not row:
            return "-1"
        ctx.db.execute(
            "UPDATE lists SET name=?,description=?,levels=?,difficulty=?,unlisted=?,"
            "version=version+1,update_date=? WHERE id=?",
            (name, desc, levels, difficulty, unlisted, t, list_id))
        return str(list_id)
    cur = ctx.db.execute(
        "INSERT INTO lists(account_id,name,description,levels,difficulty,unlisted,upload_date,update_date)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (acc["id"], name, desc, levels, difficulty, unlisted, t, t))
    return str(cur.lastrowid)


@route("deleteGJLevelList")
def delete_level_list(ctx, p):
    acc = logic.authenticate(ctx.db, p)
    if not acc:
        return "-1"
    list_id = I(p, "listID")
    if acc["is_mod"]:
        ctx.db.execute("DELETE FROM lists WHERE id=?", (list_id,))
    else:
        ctx.db.execute("DELETE FROM lists WHERE id=? AND account_id=?", (list_id, acc["id"]))
    return "1"


# leftover minor stubs
@route("getGJCommentHistory")
def comment_history(ctx, p):
    return "-2"


@route("getGJTopArtists")
def top_artists(ctx, p):
    return "-1"
