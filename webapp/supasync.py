"""Live copy of accounts, check-ins and entered locations in Supabase (Postgres).

Set two secrets (Streamlit Cloud → app → Settings → Secrets, or environment variables):

    SUPABASE_URL        = "https://<project-ref>.supabase.co"
    SUPABASE_SECRET_KEY = "sb_secret_..."      # Settings → API Keys → Secret keys

Tables come from supabase/migrations/ (applied by the Supabase GitHub integration on merge to main,
or paste the file into the SQL Editor).

Rows are sent in the background through Supabase's REST API (PostgREST), so the app never waits on
the network. On startup the app calls restore_into_db (shared with ghsync) to reload accounts and
visits, which keeps data across Streamlit Cloud restarts. Tables have Row Level Security on with no
policies, so only this server's secret key can reach them; never put that key in a browser.
"""
from __future__ import annotations

import datetime as dt
import queue
import threading
import time
from urllib.parse import urlparse

import requests

from .ghsync import SyncStatus, _setting

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# kind -> (table, columns sent, on_conflict columns for "ignore duplicates")
TABLES = {
    "users": ("sm_users", ["username", "full_name", "role", "password_hash", "created_at"], "username"),
    "visits": ("sm_visits", ["username", "location_id", "location", "lat", "lng", "arrival", "source"],
               "username,arrival"),
    "events": ("sm_location_events", ["created_at", "username", "input", "location_id", "location", "lat", "lng",
                                      "gps_lat", "gps_lng", "gps_accuracy_m", "snapped_km",
                                      "pred_1", "p_1", "pred_2", "p_2", "pred_3", "p_3"], None),
}


def _ist(naive: str) -> str:
    """App times are IST without an offset ('2027-01-02 09:00:00'); Postgres gets them with +05:30."""
    return dt.datetime.fromisoformat(str(naive)).replace(tzinfo=IST).isoformat()


def _utc(naive: str) -> str:
    """SQLite's datetime('now') is UTC without an offset."""
    return dt.datetime.fromisoformat(str(naive)).replace(tzinfo=dt.timezone.utc).isoformat()


def _to_ist_naive(value: str) -> str:
    return dt.datetime.fromisoformat(value).astimezone(IST).replace(tzinfo=None).isoformat(sep=" ")


def _to_utc_naive(value: str) -> str:
    return dt.datetime.fromisoformat(value).astimezone(dt.timezone.utc).replace(tzinfo=None).isoformat(sep=" ")


def _blank_to_none(v):
    return None if v == "" else v


class SupabaseStore:
    def __init__(self, url: str | None = None, key: str | None = None, session: requests.Session | None = None):
        self.url = (url or _setting("SUPABASE_URL") or "").rstrip("/")
        self.key = key or _setting("SUPABASE_SECRET_KEY") or _setting("SUPABASE_SERVICE_ROLE_KEY")
        self.status = SyncStatus()
        self._q: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        if not self.url or not self.key:
            self.status.reason = "SUPABASE_URL and SUPABASE_SECRET_KEY are not set."
            return
        if self.key.startswith("sb_publishable_"):
            self.status.reason = ("That is the publishable key. Use a secret key (sb_secret_...): the tables are "
                                  "locked to the server on purpose.")
            return
        self.s = session or requests.Session()
        self.s.headers.update({"apikey": self.key, "Content-Type": "application/json"})
        if self.key.startswith("eyJ"):  # legacy service_role JWT also needs the Authorization header
            self.s.headers["Authorization"] = f"Bearer {self.key}"
        try:
            r = self.s.get(f"{self.url}/rest/v1/sm_visits", params={"select": "id", "limit": 1}, timeout=15)
            if r.status_code == 404 or "PGRST205" in r.text:
                raise RuntimeError("tables not found: apply supabase/migrations/*.sql to this project first")
            if r.status_code in (401, 403):
                raise RuntimeError(f"key rejected (HTTP {r.status_code}): use the project's secret key")
            r.raise_for_status()
            self.status.enabled = True
            threading.Thread(target=self._worker, daemon=True).start()
        except Exception as e:  # bad URL/key, missing tables, network
            self.status.reason = f"Supabase is off: {e}"

    # ------------------------------------------------------------ public API
    @property
    def enabled(self) -> bool:
        return self.status.enabled

    @property
    def project_ref(self) -> str:
        return urlparse(self.url).hostname.split(".")[0] if self.url else ""

    @property
    def web_url(self) -> str:
        return f"https://supabase.com/dashboard/project/{self.project_ref}/editor"

    def append(self, kind: str, row: dict) -> None:
        """Queue a row. Returns immediately; a background thread sends it."""
        if not self.enabled:
            return
        with self._lock:
            self.status.pending += 1
        self._q.put((kind, self._shape(kind, row)))

    def read(self, kind: str) -> list[dict]:
        """All rows of a table, with times converted back to the app's format."""
        if not self.enabled:
            return []
        table, cols, _ = TABLES[kind]
        out, page = [], 1000
        while True:
            r = self.s.get(f"{self.url}/rest/v1/{table}", timeout=30,
                           params={"select": ",".join(cols), "order": "created_at.asc" if kind != "visits"
                                   else "arrival.asc", "limit": page, "offset": len(out)})
            r.raise_for_status()
            rows = r.json()
            out += rows
            if len(rows) < page:
                break
        for row in out:
            if kind == "visits" and row.get("arrival"):
                row["arrival"] = _to_ist_naive(row["arrival"])
            if kind == "users" and row.get("created_at"):
                row["created_at"] = _to_utc_naive(row["created_at"])
        return out

    # ------------------------------------------------------------ internals
    @staticmethod
    def _shape(kind: str, row: dict) -> dict:
        _, cols, _ = TABLES[kind]
        row = dict(row)
        if kind == "visits":
            row["arrival"] = _ist(row["arrival"])
        elif kind == "events":
            row.setdefault("created_at", row.pop("time", None))
            row["created_at"] = _ist(row["created_at"]) if row.get("created_at") else None
        elif kind == "users" and row.get("created_at"):
            row["created_at"] = _utc(row["created_at"])
        # Every row of a kind has the same keys (PostgREST bulk inserts require that); a missing
        # created_at is left out so the database default now() applies.
        return {c: _blank_to_none(row.get(c)) for c in cols if not (c == "created_at" and not row.get(c))}

    def _send(self, kind: str, rows: list[dict]) -> None:
        table, _, conflict = TABLES[kind]
        headers = {"Prefer": "return=minimal" + (",resolution=ignore-duplicates" if conflict else "")}
        params = {"on_conflict": conflict} if conflict else None
        for attempt in range(3):
            r = self.s.post(f"{self.url}/rest/v1/{table}", json=rows, headers=headers, params=params, timeout=30)
            if r.status_code in (200, 201, 204):
                return
            if r.status_code >= 500 and attempt < 2:
                time.sleep(1 + attempt)
                continue
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")

    def _worker(self) -> None:
        while True:
            batch = [self._q.get()]
            time.sleep(0.5)  # rows that arrive together go in one request per table
            while not self._q.empty():
                batch.append(self._q.get_nowait())
            by_kind: dict[str, list[dict]] = {}
            for kind, row in batch:
                by_kind.setdefault(kind, []).append(row)
            for kind in ("users", "visits", "events"):  # users first, so their visits have an owner
                rows = by_kind.get(kind)
                if not rows:
                    continue
                try:
                    self._send(kind, rows)
                    self.status.last_ok = time.strftime("%Y-%m-%d %H:%M:%S")
                    self.status.written += len(rows)
                    self.status.last_error = None
                    self.status.log = (self.status.log + [f"{self.status.last_ok} saved {len(rows)} {kind}"])[-20:]
                except Exception as e:
                    self.status.last_error = f"{time.strftime('%H:%M:%S')}: {e}"
                    self.status.log = (self.status.log + [f"error: {e}"])[-20:]
                finally:
                    with self._lock:
                        self.status.pending -= len(rows)
