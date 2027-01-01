import re

import pytest

from nextloc import locations as L


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from webapp import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    from webapp.app import create_app
    app = create_app(testing=True)
    with app.test_client() as c:
        yield c


def _csrf(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def _login(client, username, password):
    tok = _csrf(client)
    return client.post("/login", data={"username": username, "password": password, "csrf_token": tok})


def test_requires_login(client):
    assert client.get("/").status_code == 302


def test_bad_password(client):
    r = _login(client, "admin", "nope")
    assert "Wrong username or password" in r.get_data(as_text=True)


def test_miheer_predicts_top3(client):
    _login(client, "miheer", "Miheer@123")
    tok = _csrf(client, "/")
    home = L.BY_NAME["vidyapeetha circle"].id
    r = client.post("/api/predict", json={"location_id": home, "when": "2026-12-01T08:00"},
                    headers={"X-CSRF-Token": tok})
    data = r.get_json()
    assert r.status_code == 200, data
    assert len(data["predictions"]) == 3
    assert data["history_visits"] > 100
    # Weekday morning at home: Miheer's college should be the top guess.
    assert data["predictions"][0]["name"] == "BMS College of Engineering (BMSCE)"
    assert all(p["id"] != home for p in data["predictions"])


def test_gps_snaps_and_rejects_outside(client):
    _login(client, "miheer", "Miheer@123")
    tok = _csrf(client, "/")
    h = {"X-CSRF-Token": tok}
    r = client.post("/api/predict", json={"lat": 12.9355, "lng": 77.6250}, headers=h)  # ~Koramangala
    assert r.get_json()["current"]["name"] == "Koramangala"
    r = client.post("/api/predict", json={"lat": 19.07, "lng": 72.87}, headers=h)  # Mumbai
    assert r.status_code == 400 and "outside Bangalore" in r.get_json()["error"]


def test_csrf_enforced(client):
    _login(client, "miheer", "Miheer@123")
    r = client.post("/api/predict", json={"location_id": 0})
    assert r.status_code == 400


def test_admin_access(client):
    _login(client, "miheer", "Miheer@123")
    assert client.get("/admin").status_code == 403
    client.post("/logout", data={"csrf_token": _csrf(client, "/")})
    _login(client, "admin", "Admin@123")
    page = client.get("/admin").get_data(as_text=True)
    assert "miheer" in page and "Model comparison" in page
    assert client.get("/admin/user/miheer").status_code == 200


def test_register_and_checkin(client):
    tok = _csrf(client, "/register")
    r = client.post("/register", data={"username": "asha1", "full_name": "Asha", "password": "password123",
                                       "csrf_token": tok})
    assert r.status_code == 302
    tok = _csrf(client, "/")
    r = client.post("/api/checkin", json={"location": "Indiranagar"}, headers={"X-CSRF-Token": tok})
    assert r.get_json()["ok"]
    # cold-start user still gets 3 predictions
    r = client.post("/api/predict", json={"location": "Indiranagar"}, headers={"X-CSRF-Token": tok})
    assert len(r.get_json()["predictions"]) == 3


def test_weekday_habit(client):
    """Miheer goes to Gandhi Bazaar after college on Tue/Thu, home on other weekdays."""
    _login(client, "miheer", "Miheer@123")
    h = {"X-CSRF-Token": _csrf(client, "/")}
    college = L.BY_NAME["bms college of engineering (bmsce)"].id
    tue = client.post("/api/predict", json={"location_id": college, "when": "2026-12-01T16:10"}, headers=h).get_json()
    wed = client.post("/api/predict", json={"location_id": college, "when": "2026-12-02T16:10"}, headers=h).get_json()
    assert tue["predictions"][0]["name"] == "Gandhi Bazaar"
    assert wed["predictions"][0]["name"] == "Vidyapeetha Circle"


def test_miheer_top_two_places():
    import pandas as pd
    v = pd.read_csv(L.__file__.replace("nextloc/locations.py", "data/miheer_sample_visits.csv"))
    top2 = [L.LOCATIONS[i].name for i in v["location_id"].value_counts().index[:2]]
    assert top2 == ["BMS College of Engineering (BMSCE)", "Vidyapeetha Circle"]  # in that order


def test_tests_do_not_touch_real_db(client):
    from webapp import db
    assert "instance" not in str(db.DB_PATH)


def test_stale_sample_history_is_reloaded(client, tmp_path, monkeypatch):
    """A database kept across redeploys must pick up a changed miheer_sample_visits.csv."""
    from collections import Counter
    from webapp import db, seed
    from nextloc.locations import LOCATIONS
    conn = db.connect()
    uid = db.get_user(conn, "miheer")["id"]
    # simulate the old routine still in the DB, plus one real check-in that must survive
    conn.execute("UPDATE visits SET location_id = 0 WHERE user_id = ? AND source = 'sample'", (uid,))
    conn.execute("UPDATE meta SET value = 'old' WHERE key = 'miheer_sample'")
    db.check_in(conn, uid, 5, "2027-01-01 10:00:00", "typed")
    conn.commit()
    seed.seed()
    rows = conn.execute("SELECT location_id, source FROM visits WHERE user_id = ?", (uid,)).fetchall()
    top2 = {LOCATIONS[i].name for i, _ in Counter(r["location_id"] for r in rows).most_common(2)}
    assert top2 == {"BMS College of Engineering (BMSCE)", "Vidyapeetha Circle"}
    assert sum(r["source"] == "typed" for r in rows) == 1
