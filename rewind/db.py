from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS imports(
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
  size INTEGER, imported_at TEXT, cov_start TEXT, cov_end TEXT, certainty TEXT, n_rows INTEGER, note TEXT,
  export_date TEXT, batch TEXT, reader INTEGER);
CREATE TABLE IF NOT EXISTS bank_raw(
  import_id INTEGER NOT NULL, key TEXT NOT NULL, occ INTEGER NOT NULL, date TEXT NOT NULL,
  description TEXT, account TEXT, amount REAL NOT NULL, category TEXT, subcategory TEXT,
  PRIMARY KEY(import_id, key, occ));
CREATE TABLE IF NOT EXISTS events(
  uid TEXT PRIMARY KEY, import_id INTEGER NOT NULL, source TEXT NOT NULL, kind TEXT, date TEXT NOT NULL,
  start TEXT, end TEXT, precision TEXT NOT NULL, title TEXT, subtitle TEXT, meta TEXT);
CREATE INDEX IF NOT EXISTS ix_events_date ON events(date);
CREATE TABLE IF NOT EXISTS event_private(uid TEXT PRIMARY KEY, amount REAL);
-- un même événement peut figurer dans plusieurs exports (historique complet redonné) : on garde chaque appartenance
CREATE TABLE IF NOT EXISTS event_imports(uid TEXT NOT NULL, import_id INTEGER NOT NULL, PRIMARY KEY(uid, import_id));
-- classement public Top 10 Netflix par pays (semaine = dimanche de clôture) : un import le remplace, sans doublon
CREATE TABLE IF NOT EXISTS top10(country TEXT NOT NULL, week TEXT NOT NULL, category TEXT NOT NULL, rank INTEGER NOT NULL,
  show_title TEXT NOT NULL, season_title TEXT, cum_weeks INTEGER, PRIMARY KEY(country, week, category, rank));
CREATE TABLE IF NOT EXISTS top10_imports(id INTEGER PRIMARY KEY, sha256 TEXT, source TEXT, imported_at TEXT,
  countries TEXT, first_week TEXT, last_week TEXT, n_rows INTEGER);
"""


def connect(path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(imports)")}
    for c, typ in (("export_date", "TEXT"), ("batch", "TEXT"), ("reader", "INTEGER")):   # base créée par une version antérieure
        if c not in cols:
            con.execute(f"ALTER TABLE imports ADD COLUMN {c} {typ}")
    return con
