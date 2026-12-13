"""SQLite schema and connection helper."""
from __future__ import annotations

import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  pw_hash TEXT NOT NULL,
  gjp2 TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  is_mod INTEGER NOT NULL DEFAULT 0,     -- 0 none, 1 mod, 2 elder mod
  banned INTEGER NOT NULL DEFAULT 0,
  created INTEGER NOT NULL,
  ip TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL DEFAULT 0,
  udid TEXT NOT NULL DEFAULT '',
  username TEXT NOT NULL,
  stars INTEGER NOT NULL DEFAULT 0, demons INTEGER NOT NULL DEFAULT 0,
  diamonds INTEGER NOT NULL DEFAULT 0, moons INTEGER NOT NULL DEFAULT 0,
  coins INTEGER NOT NULL DEFAULT 0, user_coins INTEGER NOT NULL DEFAULT 0,
  icon INTEGER NOT NULL DEFAULT 1, color1 INTEGER NOT NULL DEFAULT 0,
  color2 INTEGER NOT NULL DEFAULT 3, icon_type INTEGER NOT NULL DEFAULT 0,
  special INTEGER NOT NULL DEFAULT 0,
  acc_icon INTEGER NOT NULL DEFAULT 1, acc_ship INTEGER NOT NULL DEFAULT 1,
  acc_ball INTEGER NOT NULL DEFAULT 1, acc_bird INTEGER NOT NULL DEFAULT 1,
  acc_dart INTEGER NOT NULL DEFAULT 1, acc_robot INTEGER NOT NULL DEFAULT 1,
  acc_glow INTEGER NOT NULL DEFAULT 0, acc_spider INTEGER NOT NULL DEFAULT 1,
  acc_explosion INTEGER NOT NULL DEFAULT 1, acc_swing INTEGER NOT NULL DEFAULT 1,
  acc_jetpack INTEGER NOT NULL DEFAULT 1,
  creator_points INTEGER NOT NULL DEFAULT 0,
  msg_state INTEGER NOT NULL DEFAULT 0, friend_state INTEGER NOT NULL DEFAULT 0,
  comment_state INTEGER NOT NULL DEFAULT 0,
  youtube TEXT NOT NULL DEFAULT '', twitter TEXT NOT NULL DEFAULT '',
  twitch TEXT NOT NULL DEFAULT '',
  hidden_lb INTEGER NOT NULL DEFAULT 0,
  last_played INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_users_acc ON users(account_id);
CREATE INDEX IF NOT EXISTS ix_users_udid ON users(udid);
CREATE TABLE IF NOT EXISTS levels(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  level_string TEXT NOT NULL, extra_string TEXT NOT NULL DEFAULT '0',
  level_info TEXT NOT NULL DEFAULT '0',
  version INTEGER NOT NULL DEFAULT 1, length INTEGER NOT NULL DEFAULT 0,
  audio_track INTEGER NOT NULL DEFAULT 0, song_id INTEGER NOT NULL DEFAULT 0,
  game_version INTEGER NOT NULL DEFAULT 21, binary_version INTEGER NOT NULL DEFAULT 0,
  objects INTEGER NOT NULL DEFAULT 0, coins INTEGER NOT NULL DEFAULT 0,
  requested_stars INTEGER NOT NULL DEFAULT 0, two_player INTEGER NOT NULL DEFAULT 0,
  original INTEGER NOT NULL DEFAULT 0, password TEXT NOT NULL DEFAULT '0',
  unlisted INTEGER NOT NULL DEFAULT 0, ldm INTEGER NOT NULL DEFAULT 0,
  wt INTEGER NOT NULL DEFAULT 0, wt2 INTEGER NOT NULL DEFAULT 0,
  stars INTEGER NOT NULL DEFAULT 0, difficulty INTEGER NOT NULL DEFAULT 0,
  demon INTEGER NOT NULL DEFAULT 0, demon_diff INTEGER NOT NULL DEFAULT 0,
  auto INTEGER NOT NULL DEFAULT 0, featured INTEGER NOT NULL DEFAULT 0,
  epic INTEGER NOT NULL DEFAULT 0, verified_coins INTEGER NOT NULL DEFAULT 0,
  downloads INTEGER NOT NULL DEFAULT 0, likes INTEGER NOT NULL DEFAULT 0,
  reports INTEGER NOT NULL DEFAULT 0,
  upload_date INTEGER NOT NULL, update_date INTEGER NOT NULL,
  rate_date INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_levels_user ON levels(user_id);
CREATE TABLE IF NOT EXISTS comments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  level_id INTEGER NOT NULL, user_id INTEGER NOT NULL, account_id INTEGER NOT NULL DEFAULT 0,
  comment TEXT NOT NULL, likes INTEGER NOT NULL DEFAULT 0,
  percent INTEGER NOT NULL DEFAULT 0, ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_comments_level ON comments(level_id);
CREATE TABLE IF NOT EXISTS acc_comments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  comment TEXT NOT NULL, likes INTEGER NOT NULL DEFAULT 0, ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS actions(            -- de-duplication of likes / downloads
  kind TEXT NOT NULL, item INTEGER NOT NULL, who TEXT NOT NULL,
  PRIMARY KEY(kind, item, who)
);
CREATE TABLE IF NOT EXISTS level_scores(
  level_id INTEGER NOT NULL, account_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  percent INTEGER NOT NULL, coins INTEGER NOT NULL DEFAULT 0, ts INTEGER NOT NULL,
  PRIMARY KEY(level_id, account_id)
);
CREATE TABLE IF NOT EXISTS songs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, artist TEXT NOT NULL DEFAULT 'Unknown',
  artist_id INTEGER NOT NULL DEFAULT 1, size_mb REAL NOT NULL DEFAULT 0,
  url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS daily(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  level_id INTEGER NOT NULL, type INTEGER NOT NULL DEFAULT 0, start_ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cloud_saves(
  account_id INTEGER PRIMARY KEY, data TEXT NOT NULL, ts INTEGER NOT NULL
);
"""


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)  # autocommit
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(path) -> None:
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
    finally:
        conn.close()


def now() -> int:
    return int(time.time())
