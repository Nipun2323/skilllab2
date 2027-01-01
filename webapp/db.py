"""SQLite storage for accounts and visit history."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "instance" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'user')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    location_id INTEGER NOT NULL,
    arrival TEXT NOT NULL,
    departure TEXT,
    source TEXT NOT NULL DEFAULT 'checkin'
);
CREATE INDEX IF NOT EXISTS idx_visits_user ON visits(user_id, arrival);
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    location_id INTEGER NOT NULL,
    input_mode TEXT NOT NULL,
    predicted TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or DB_PATH  # resolved at call time so tests can point DB_PATH elsewhere
    path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: Streamlit fragments may rerun on a different thread than the one that connected
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def create_user(conn, username: str, full_name: str, password: str, role: str = "user") -> int:
    cur = conn.execute(
        "INSERT INTO users (username, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
        (username.lower().strip(), full_name.strip(), generate_password_hash(password), role))
    conn.commit()
    return cur.lastrowid


def get_user(conn, username: str):
    return conn.execute("SELECT * FROM users WHERE username = ?", (username.lower().strip(),)).fetchone()


def get_user_by_id(conn, uid: int):
    return conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def history_df(conn, uid: int) -> pd.DataFrame:
    rows = conn.execute(
        "SELECT location_id, arrival, departure FROM visits WHERE user_id = ? ORDER BY arrival", (uid,)).fetchall()
    df = pd.DataFrame([dict(r) for r in rows], columns=["location_id", "arrival", "departure"])
    if len(df):
        df["arrival"] = pd.to_datetime(df["arrival"])
        df["departure"] = pd.to_datetime(df["departure"]).fillna(df["arrival"])
    return df


def last_visits(conn, uid: int, n: int = 2):
    return conn.execute(
        "SELECT * FROM visits WHERE user_id = ? ORDER BY arrival DESC LIMIT ?", (uid, n)).fetchall()


def check_in(conn, uid: int, location_id: int, when: str, source: str = "checkin") -> None:
    last = last_visits(conn, uid, 1)
    if last and last[0]["location_id"] == location_id and last[0]["departure"] is None:
        return  # already here
    if last and last[0]["departure"] is None:
        conn.execute("UPDATE visits SET departure = ? WHERE id = ?", (when, last[0]["id"]))
    conn.execute("INSERT INTO visits (user_id, location_id, arrival, source) VALUES (?, ?, ?, ?)",
                 (uid, location_id, when, source))
    conn.commit()
