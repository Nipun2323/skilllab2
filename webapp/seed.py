"""Create the database with the sample admin account and Miheer's history.

Usage: python -m webapp.seed [--reset]
"""
from __future__ import annotations

import argparse
import hashlib

import pandas as pd

from . import db

ADMIN = {"username": "admin", "full_name": "Administrator", "password": "Admin@123", "role": "admin"}
MIHEER = {"username": "miheer", "full_name": "Miheer", "password": "Miheer@123", "role": "user"}
VISITS_CSV = db.ROOT / "data" / "miheer_sample_visits.csv"


def seed(reset: bool = False) -> None:
    if reset and db.DB_PATH.exists():
        db.DB_PATH.unlink()
    conn = db.connect()
    db.init(conn)
    for acct in (ADMIN, MIHEER):
        if not db.get_user(conn, acct["username"]):
            db.create_user(conn, acct["username"], acct["full_name"], acct["password"], acct["role"])
            print(f"created {acct['role']} account: {acct['username']} / {acct['password']}")
    uid = db.get_user(conn, "miheer")["id"]
    if not VISITS_CSV.exists():
        raise SystemExit(f"{VISITS_CSV} missing. Run: python -m nextloc.train")
    # Reload Miheer's sample history whenever the CSV changes. A server that keeps its database across
    # redeploys (e.g. Streamlit Cloud) would otherwise keep serving an old version of his routine.
    # Only rows with source 'sample' are replaced; his own check-ins are kept.
    version = hashlib.sha256(VISITS_CSV.read_bytes()).hexdigest()[:16]
    row = conn.execute("SELECT value FROM meta WHERE key='miheer_sample'").fetchone()
    if not row or row["value"] != version:
        v = pd.read_csv(VISITS_CSV)
        v = v[v["user_id"] == "miheer"]
        conn.execute("DELETE FROM visits WHERE user_id = ? AND source = 'sample'", (uid,))
        conn.executemany(
            "INSERT INTO visits (user_id, location_id, arrival, departure, source) VALUES (?, ?, ?, ?, 'sample')",
            [(uid, int(r.location_id), str(r.arrival)[:19], str(r.departure)[:19]) for r in v.itertuples()])
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('miheer_sample', ?)", (version,))
        conn.commit()
        print(f"loaded {len(v)} sample visits for miheer (version {version})")
    conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete the database first")
    seed(ap.parse_args().reset)
