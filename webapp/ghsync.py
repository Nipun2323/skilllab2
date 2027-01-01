"""Save live app data (check-ins, location events, accounts) to CSV files in a GitHub repo.

Why a separate branch (default `live-data`): Streamlit Community Cloud redeploys the app on
every commit to the branch it runs from. Writing each check-in to `main` would restart the
app for everyone. Writes go to their own branch, which you can browse on GitHub.

Privacy: the repo may be public, so
  * location rows hold the snapped Bangalore place (name + its fixed coordinates), never the
    raw GPS fix;
  * accounts (which include password hashes) are only written if the repo is private.

Configuration (Streamlit secrets or environment variables):
  GITHUB_TOKEN        fine-grained token with "Contents: read and write" on the repo (required)
  GITHUB_REPO         owner/name, default Nipun2323/skilllab2
  GITHUB_DATA_BRANCH  default live-data
"""
from __future__ import annotations

import base64
import csv
import io
import os
import queue
import threading
import time
from dataclasses import dataclass, field

import requests

API = "https://api.github.com"
DATA_DIR = "data/live"

FILES = {
    "visits": ("visits.csv", ["username", "location_id", "location", "lat", "lng", "arrival", "source"]),
    "events": ("location_events.csv", ["time", "username", "input", "location", "snapped_km",
                                       "pred_1", "p_1", "pred_2", "p_2", "pred_3", "p_3"]),
    "users": ("users.csv", ["username", "full_name", "role", "password_hash", "created_at"]),
}


def _setting(name: str, default: str | None = None) -> str | None:
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:  # no secrets file, or not running under Streamlit
        pass
    return os.environ.get(name, default)


@dataclass
class SyncStatus:
    enabled: bool = False
    reason: str = ""
    private_repo: bool | None = None
    last_ok: str | None = None
    last_error: str | None = None
    pending: int = 0
    written: int = 0
    last_commit_url: str | None = None   # link to the latest data commit on GitHub
    last_file: str | None = None         # file the latest commit changed
    log: list[str] = field(default_factory=list)


class GitHubStore:
    def __init__(self, token: str | None = None, repo: str | None = None, branch: str | None = None):
        self.token = token or _setting("GITHUB_TOKEN")
        self.repo = repo or _setting("GITHUB_REPO", "Nipun2323/skilllab2")
        self.branch = branch or _setting("GITHUB_DATA_BRANCH", "live-data")
        self.status = SyncStatus()
        self._q: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        if not self.token:
            self.status.reason = "GITHUB_TOKEN is not set, so data is only kept on the server."
            return
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})
        try:
            r = self.s.get(f"{API}/repos/{self.repo}", timeout=15)
            r.raise_for_status()
            info = r.json()
            self.default_branch = info["default_branch"]
            self.status.private_repo = bool(info["private"])
            self._ensure_branch()
            self.status.enabled = True
            threading.Thread(target=self._worker, daemon=True).start()
        except Exception as e:  # bad token, no access, network
            self.status.reason = f"GitHub sync is off: {e}"

    # ------------------------------------------------------------ public API
    @property
    def enabled(self) -> bool:
        return self.status.enabled

    @property
    def web_url(self) -> str:
        return f"https://github.com/{self.repo}/tree/{self.branch}/{DATA_DIR}"

    def file_url(self, kind: str) -> str:
        return f"https://github.com/{self.repo}/blob/{self.branch}/{DATA_DIR}/{FILES[kind][0]}"

    @property
    def commits_url(self) -> str:
        return f"https://github.com/{self.repo}/commits/{self.branch}/{DATA_DIR}"

    def append(self, kind: str, row: dict) -> None:
        """Queue a row for the given file. Returns immediately; a background thread commits it."""
        if not self.enabled:
            return
        if kind == "users" and not self.status.private_repo:
            return  # never publish password hashes in a public repo
        with self._lock:
            self.status.pending += 1
        self._q.put((kind, row))

    def read(self, kind: str) -> list[dict]:
        if not self.enabled:
            return []
        text, _ = self._get(FILES[kind][0])
        return list(csv.DictReader(io.StringIO(text))) if text else []

    # ------------------------------------------------------------ internals
    def _ensure_branch(self) -> None:
        r = self.s.get(f"{API}/repos/{self.repo}/git/ref/heads/{self.branch}", timeout=15)
        if r.status_code == 200:
            return
        base = self.s.get(f"{API}/repos/{self.repo}/git/ref/heads/{self.default_branch}", timeout=15)
        base.raise_for_status()
        c = self.s.post(f"{API}/repos/{self.repo}/git/refs", timeout=15,
                        json={"ref": f"refs/heads/{self.branch}", "sha": base.json()["object"]["sha"]})
        if c.status_code not in (201, 422):  # 422: created meanwhile
            c.raise_for_status()

    def _get(self, name: str) -> tuple[str | None, str | None]:
        r = self.s.get(f"{API}/repos/{self.repo}/contents/{DATA_DIR}/{name}", params={"ref": self.branch},
                       timeout=20)
        if r.status_code == 404:
            return None, None
        r.raise_for_status()
        j = r.json()
        if j.get("encoding") == "base64" and j.get("content"):
            return base64.b64decode(j["content"]).decode(), j["sha"]
        # files over 1 MB come back without content; fetch the raw blob
        raw = self.s.get(j["download_url"], timeout=30)
        raw.raise_for_status()
        return raw.text, j["sha"]

    def _commit(self, kind: str, rows: list[dict]) -> None:
        name, header = FILES[kind]
        for attempt in range(4):
            text, sha = self._get(name)
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=header, extrasaction="ignore", lineterminator="\n")
            if not text:
                w.writeheader()
            w.writerows(rows)
            new = (text or "")
            if new and not new.endswith("\n"):
                new += "\n"
            new += buf.getvalue()
            body = {"message": f"live data: +{len(rows)} {kind} row{'s' if len(rows) != 1 else ''}",
                    "content": base64.b64encode(new.encode()).decode(), "branch": self.branch}
            if sha:
                body["sha"] = sha
            r = self.s.put(f"{API}/repos/{self.repo}/contents/{DATA_DIR}/{name}", json=body, timeout=30)
            if r.status_code in (200, 201):
                self.status.last_commit_url = (r.json().get("commit") or {}).get("html_url")
                self.status.last_file = name
                return
            if r.status_code in (409, 422) and attempt < 3:  # someone else wrote first: re-read and retry
                time.sleep(1 + attempt)
                continue
            r.raise_for_status()

    def _worker(self) -> None:
        while True:
            kind, row = self._q.get()
            batch = {kind: [row]}
            time.sleep(1.5)  # gather rows that arrive together into one commit per file
            while not self._q.empty():
                k, r = self._q.get_nowait()
                batch.setdefault(k, []).append(r)
            n = sum(len(v) for v in batch.values())
            try:
                for k, rows in batch.items():
                    self._commit(k, rows)
                self.status.last_ok = time.strftime("%Y-%m-%d %H:%M:%S")
                self.status.written += n
                self.status.last_error = None
                self.status.log = (self.status.log + [f"{self.status.last_ok} saved {n} row(s)"])[-20:]
            except Exception as e:
                self.status.last_error = f"{time.strftime('%H:%M:%S')}: {e}"
                self.status.log = (self.status.log + [f"error: {e}"])[-20:]
            finally:
                with self._lock:
                    self.status.pending -= n


def restore_into_db(store: GitHubStore, conn) -> int:
    """On startup, load accounts and visits saved on GitHub back into the (fresh) SQLite db."""
    if not store.enabled:
        return 0
    from nextloc.locations import LOCATIONS
    restored = 0
    for u in store.read("users"):
        if not conn.execute("SELECT 1 FROM users WHERE username=?", (u["username"],)).fetchone():
            conn.execute("INSERT INTO users (username, full_name, password_hash, role, created_at) "
                         "VALUES (?,?,?,?,?)", (u["username"], u["full_name"], u["password_hash"],
                                                u["role"] if u["role"] in ("admin", "user") else "user",
                                                u["created_at"]))
    ids = {r["username"]: r["id"] for r in conn.execute("SELECT id, username FROM users")}
    for v in store.read("visits"):
        uid = ids.get(v["username"])
        try:
            lid = int(v["location_id"])
        except (TypeError, ValueError):
            continue
        if uid is None or not 0 <= lid < len(LOCATIONS):
            continue
        if conn.execute("SELECT 1 FROM visits WHERE user_id=? AND arrival=?", (uid, v["arrival"])).fetchone():
            continue
        conn.execute("INSERT INTO visits (user_id, location_id, arrival, source) VALUES (?,?,?,?)",
                     (uid, lid, v["arrival"], v.get("source") or "checkin"))
        restored += 1
    # close open visits so only the latest one per user is "current"
    conn.execute("""UPDATE visits SET departure = (
                        SELECT MIN(v2.arrival) FROM visits v2 WHERE v2.user_id = visits.user_id
                        AND v2.arrival > visits.arrival)
                    WHERE departure IS NULL AND EXISTS (
                        SELECT 1 FROM visits v2 WHERE v2.user_id = visits.user_id AND v2.arrival > visits.arrival)""")
    conn.commit()
    return restored
