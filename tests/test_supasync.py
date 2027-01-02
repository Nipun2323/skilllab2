"""SupabaseStore against an in-memory fake of Supabase's REST API (PostgREST)."""
import datetime as dt
import time

import pytest

from webapp import db, ghsync, supasync

URL = "https://abcdefgh.supabase.co"


class Resp:
    def __init__(self, status, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSupabase:
    """Enough of PostgREST: GET with select/order/limit/offset, POST bulk insert with
    on_conflict + resolution=ignore-duplicates, and the same-keys rule for bulk inserts."""

    def __init__(self, key_ok="sb_secret_test", tables=True):
        self.headers = {}
        self.key_ok, self.tables_exist = key_ok, tables
        self.rows = {t: [] for t, _, _ in supasync.TABLES.values()}
        self.posts = 0

    def _table(self, url):
        return url.split("/rest/v1/", 1)[1]

    def _auth(self):
        return self.headers.get("apikey") == self.key_ok

    def get(self, url, params=None, timeout=None):
        if not self._auth():
            return Resp(401, text="Invalid API key")
        if not self.tables_exist:
            return Resp(404, text='{"code":"PGRST205"}')
        rows = self.rows[self._table(url)]
        col, _, direction = (params.get("order") or "id.asc").partition(".")
        rows = sorted(rows, key=lambda r: r.get(col) or "", reverse=direction == "desc")
        off, lim = int(params.get("offset", 0)), int(params.get("limit", 1000))
        cols = params["select"].split(",")
        return Resp(200, [{c: r.get(c) for c in cols} for r in rows[off:off + lim]])

    def post(self, url, json=None, headers=None, params=None, timeout=None):
        assert self._auth()
        if len({tuple(sorted(r)) for r in json}) > 1:
            return Resp(400, text="PGRST102 All object keys must match")
        table = self._table(url)
        keys = (params or {}).get("on_conflict")
        for r in json:
            r = dict(r)
            r.setdefault("created_at", dt.datetime.now(dt.timezone.utc).isoformat())
            if keys and any(all(o.get(k) == r.get(k) for k in keys.split(",")) for o in self.rows[table]):
                assert "ignore-duplicates" in headers["Prefer"]
                continue
            r["id"] = len(self.rows[table]) + 1
            self.rows[table].append(r)
        self.posts += 1
        return Resp(201)


def wait(store):
    for _ in range(100):
        if store.status.pending == 0:
            return
        time.sleep(0.05)
    raise AssertionError("rows were not sent")


def make(fake=None, key="sb_secret_test"):
    fake = fake or FakeSupabase()
    return supasync.SupabaseStore(URL, key, session=fake), fake


def test_off_without_settings(monkeypatch):
    for k in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        monkeypatch.delenv(k, raising=False)
    s = supasync.SupabaseStore()
    assert not s.enabled and "SUPABASE_URL" in s.status.reason
    s.append("visits", {"username": "x"})  # no-op


def test_rejects_publishable_key_and_bad_key_and_missing_tables():
    assert "publishable" in make(key="sb_publishable_abc")[0].status.reason
    assert "key rejected" in make(key="sb_secret_wrong")[0].status.reason
    assert "tables not found" in make(FakeSupabase(tables=False))[0].status.reason


def test_visits_and_events_are_sent_live():
    store, fake = make()
    assert store.enabled and store.project_ref == "abcdefgh"
    store.append("visits", {"username": "miheer", "location_id": 42, "location": "BMS College of Engineering (BMSCE)",
                            "lat": 12.9412, "lng": 77.5655, "arrival": "2027-01-02 09:00:00", "source": "live GPS"})
    store.append("events", {"time": "2027-01-02 09:00:00", "username": "miheer", "input": "live GPS",
                            "location": "BMS College of Engineering (BMSCE)", "location_id": 42,
                            "lat": 12.9412, "lng": 77.5655, "gps_lat": 12.94131, "gps_lng": 77.56549,
                            "gps_accuracy_m": 18.0, "snapped_km": 0.03, "pred_1": "Gandhi Bazaar", "p_1": 0.71,
                            "pred_2": "Vidyapeetha Circle", "p_2": 0.2, "pred_3": "VV Puram Food Street", "p_3": 0.04})
    store.append("events", {"time": "2027-01-02 10:00:00", "username": "miheer", "input": "typed",
                            "location": "Gandhi Bazaar", "location_id": 44, "lat": 12.9447, "lng": 77.5716,
                            "gps_lat": None, "gps_lng": None, "gps_accuracy_m": None, "snapped_km": "",
                            "pred_1": "a", "p_1": 0.5, "pred_2": "b", "p_2": 0.3, "pred_3": "c", "p_3": 0.1})
    wait(store)
    assert store.status.last_error is None, store.status.last_error
    v = fake.rows["sm_visits"][0]
    assert v["arrival"] == "2027-01-02T09:00:00+05:30" and v["source"] == "live GPS"
    e = fake.rows["sm_location_events"]
    assert len(e) == 2 and e[0]["gps_lat"] == 12.94131 and e[0]["created_at"] == "2027-01-02T09:00:00+05:30"
    assert e[1]["snapped_km"] is None  # blank -> NULL, not ""


def test_restart_restores_accounts_and_visits(tmp_path, monkeypatch):
    store, fake = make()
    store.append("users", {"username": "asha", "full_name": "Asha", "role": "user", "password_hash": "h",
                           "created_at": "2027-01-02 03:30:00"})
    for t in ("2027-01-02 09:00:00", "2027-01-02 13:15:00", "2027-01-02 09:00:00"):  # last one is a duplicate
        store.append("visits", {"username": "asha", "location_id": 0, "location": "Koramangala 5th Block",
                                "lat": 12.93, "lng": 77.62, "arrival": t, "source": "typed"})
    wait(store)
    assert len(fake.rows["sm_visits"]) == 2  # duplicate ignored by on_conflict
    # a fresh server: empty SQLite, same Supabase
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    conn = db.connect()
    db.init(conn)
    assert ghsync.restore_into_db(store, conn) == 2
    u = db.get_user(conn, "asha")
    assert u and u["created_at"] == "2027-01-02 03:30:00"
    arrivals = [r["arrival"] for r in conn.execute("SELECT arrival FROM visits WHERE user_id=? ORDER BY arrival",
                                                   (u["id"],))]
    assert arrivals == ["2027-01-02 09:00:00", "2027-01-02 13:15:00"]  # back in the app's IST format
    assert ghsync.restore_into_db(store, conn) == 0  # idempotent


@pytest.mark.parametrize("value,expected", [("2027-01-02T03:30:00+00:00", "2027-01-02 09:00:00"),
                                            ("2027-01-02T09:00:00+05:30", "2027-01-02 09:00:00")])
def test_time_round_trip(value, expected):
    assert supasync._to_ist_naive(value) == expected
