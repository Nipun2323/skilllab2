import datetime as dt

import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    from webapp import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    at = AppTest.from_file("../streamlit_app.py", default_timeout=60)
    at.run()
    return at


def _login(at, username, password):
    at.text_input[0].input(username)
    at.text_input[1].input(password)
    at.button[0].click().run()


def _html(at):
    return " ".join(m.value for m in at.markdown)


def test_miheer_predicts_and_checks_in(app):
    assert not app.exception
    _login(app, "miheer", "Miheer@123")
    assert not app.exception, app.exception
    assert "Where would miheer <span>go next?</span>" in _html(app)
    next(s for s in app.selectbox if s.label == "Location").set_value("Vidyapeetha Circle")
    next(r for r in app.radio if r.label == "Predict for").set_value("Pick a day & time")
    app.run()
    app.date_input[0].set_value(dt.date(2026, 12, 1))
    app.time_input[0].set_value(dt.time(8, 0))
    next(b for b in app.button if "Predict my next location" in b.label).click().run()
    assert not app.exception, app.exception
    page = _html(app)
    first = page.index('class="rank"')
    assert ">01</div><div class=\"body\"><div class=\"name\">BMS College of Engineering (BMSCE)" in page[first:first + 300]
    assert any("BMS College" in t.value for t in app.toast)  # pop-up notification
    # "Save this location to my history" is on by default, so a check-in was recorded
    from webapp import db
    c = db.connect()
    src = c.execute("SELECT source FROM visits ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert src == "typed"


def test_wrong_password(app):
    _login(app, "miheer", "nope")
    assert any("Wrong username" in e.value for e in app.error)


def test_admin_page(app):
    _login(app, "admin", "Admin@123")
    assert not app.exception, app.exception
    html = _html(app)
    assert "Admin <span>dashboard</span>" in html and "Model top-3 accuracy" in html
    assert any(t.label.endswith("Saved data") for t in app.tabs)
