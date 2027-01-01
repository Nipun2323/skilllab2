"""GitHub sync against an in-memory fake of the GitHub REST API (no network)."""
import base64
import time

import pytest

from webapp import db, ghsync


class FakeResp:
    def __init__(self, status, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeGitHub:
    def __init__(self, private):
        self.private = private
        self.refs = {"main": "sha-main"}
        self.files = {}  # (branch, path) -> (text, sha)
        self.commits = 0
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        if url.endswith("/repos/o/r"):
            return FakeResp(200, {"default_branch": "main", "private": self.private})
        if "/git/ref/heads/" in url:
            b = url.rsplit("/", 1)[1]
            return FakeResp(200, {"object": {"sha": self.refs[b]}}) if b in self.refs else FakeResp(404)
        if "/contents/" in url:
            path = url.split("/contents/", 1)[1]
            f = self.files.get((params["ref"], path))
            if not f:
                return FakeResp(404)
            return FakeResp(200, {"encoding": "base64", "content": base64.b64encode(f[0].encode()).decode(),
                                  "sha": f[1]})
        raise AssertionError(url)

    def post(self, url, json=None, timeout=None):
        assert url.endswith("/git/refs")
        self.refs[json["ref"].rsplit("/", 1)[1]] = json["sha"]
        return FakeResp(201, {"commit": {"html_url": f"https://github.com/o/r/commit/sha{self.commits}"}})

    def put(self, url, json=None, timeout=None):
        path = url.split("/contents/", 1)[1]
        key = (json["branch"], path)
        old = self.files.get(key)
        if old and json.get("sha") != old[1]:
            return FakeResp(409)
        self.commits += 1
        self.files[key] = (base64.b64decode(json["content"]).decode(), f"sha{self.commits}")
        return FakeResp(201, {"commit": {"html_url": f"https://github.com/o/r/commit/sha{self.commits}"}})


def make_store(monkeypatch, private):
    fake = FakeGitHub(private)
    monkeypatch.setattr(ghsync.requests, "Session", lambda: fake)
    return ghsync.GitHubStore(token="t", repo="o/r", branch="live-data"), fake


def wait(store):
    for _ in range(100):
        if store.status.pending == 0:
            return
        time.sleep(0.1)
    raise AssertionError("sync did not finish")


def test_disabled_without_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    s = ghsync.GitHubStore()
    assert not s.enabled and "GITHUB_TOKEN" in s.status.reason
    s.append("visits", {"username": "x"})  # no-op, no error


def test_appends_rows_on_data_branch(monkeypatch):
    store, fake = make_store(monkeypatch, private=False)
    assert store.enabled and "live-data" in fake.refs
    store.append("visits", {"username": "miheer", "location_id": 43, "location": "Vidyapeetha Circle",
                            "lat": 12.9355, "lng": 77.5605, "arrival": "2027-01-01 09:00:00", "source": "typed"})
    wait(store)
    store.append("visits", {"username": "miheer", "location_id": 42, "location": "BMS College of Engineering (BMSCE)",
                            "lat": 12.9412, "lng": 77.5655, "arrival": "2027-01-01 10:00:00", "source": "live GPS"})
    wait(store)
    text = fake.files[("live-data", "data/live/visits.csv")][0].splitlines()
    assert text[0].startswith("username,location_id") and len(text) == 3
    assert "BMSCE" in text[2] and ("main", "data/live/visits.csv") not in fake.files
    # public repo: accounts (password hashes) are never written
    store.append("users", {"username": "a", "password_hash": "h"})
    wait(store)
    assert ("live-data", "data/live/users.csv") not in fake.files


def test_private_repo_saves_accounts_and_restores(monkeypatch, tmp_path):
    store, fake = make_store(monkeypatch, private=True)
    store.append("users", {"username": "asha", "full_name": "Asha", "role": "user", "password_hash": "h",
                           "created_at": "2027-01-01 00:00:00"})
    store.append("visits", {"username": "asha", "location_id": 0, "location": "Koramangala", "lat": 0, "lng": 0,
                            "arrival": "2027-01-01 09:00:00", "source": "typed"})
    wait(store)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    c = db.connect()
    db.init(c)
    assert ghsync.restore_into_db(store, c) == 1
    assert ghsync.restore_into_db(store, c) == 0  # idempotent
    assert c.execute("SELECT full_name FROM users WHERE username='asha'").fetchone()[0] == "Asha"


def test_links_to_latest_commit(monkeypatch):
    store, fake = make_store(monkeypatch, private=False)
    store.append("visits", {"username": "miheer", "location_id": 42, "location": "BMS College of Engineering (BMSCE)",
                            "lat": 12.94, "lng": 77.57, "arrival": "2027-01-01 09:00:00", "source": "typed"})
    wait(store)
    assert store.status.last_commit_url.endswith(f"/commit/sha{fake.commits}")
    assert store.status.last_file == "visits.csv"
    assert store.file_url("visits").endswith("/blob/live-data/data/live/visits.csv")
