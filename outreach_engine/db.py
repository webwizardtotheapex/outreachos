"""SQLite state — all local, no external service.

Tracks every contact's place in the sequence, a full event log, the suppression
list (replied / unsubscribed / bounced never get emailed again), warm-up
activity, and meta (e.g. the warm-up start date that drives the ramp).
"""
from __future__ import annotations

import datetime as _dt
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  first_name TEXT, company TEXT, sale_domain TEXT,
  bin INTEGER, value_mid REAL, durability TEXT, hook TEXT,
  status TEXT DEFAULT 'queued',          -- queued|active|replied|unsubscribed|bounced|done
  seq_step INTEGER DEFAULT 0,            -- last step number sent (0 = none yet)
  last_sent_at TEXT, last_message_id TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, email TEXT, type TEXT, step INTEGER, ts TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS suppression (
  email TEXT PRIMARY KEY, reason TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS warmup_log (
  id INTEGER PRIMARY KEY, ts TEXT, from_addr TEXT, to_addr TEXT, subject TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def get_meta(con, key, default=None):
    row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(con, key, value):
    con.execute("INSERT INTO meta(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    con.commit()


def log_event(con, email, type_, step=None, detail=""):
    con.execute("INSERT INTO events(email,type,step,ts,detail) VALUES(?,?,?,?,?)",
                (email, type_, step, now(), detail))
    con.commit()


def suppress(con, email, reason):
    con.execute("INSERT INTO suppression(email,reason,ts) VALUES(?,?,?) "
                "ON CONFLICT(email) DO UPDATE SET reason=excluded.reason, ts=excluded.ts",
                (email, reason, now()))
    con.execute("UPDATE contacts SET status=? WHERE email=?", (reason, email))
    con.commit()


def is_suppressed(con, email) -> bool:
    return con.execute("SELECT 1 FROM suppression WHERE email=?", (email,)).fetchone() is not None


def sent_today(con, day: str) -> int:
    row = con.execute(
        "SELECT COUNT(*) c FROM events WHERE type='send' AND substr(ts,1,10)=?", (day,)
    ).fetchone()
    return row["c"] if row else 0
