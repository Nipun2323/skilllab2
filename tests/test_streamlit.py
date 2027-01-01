import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    from webapp import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    at = AppTest.from_file("../streamlit_app.py", default_timeout=60)
    at.run()
    return at


def _login(at, username, password):
    at.text_input[0].input(username)
    at.text_input[1].input(password)
    at.button[0].click().run()


def test_login_page_then_miheer_predicts(app):
    assert not app.exception
    assert "NextStop Bangalore" in app.title[0].value
    _login(app, "miheer", "Miheer@123")
    assert not app.exception
    assert "where to next" in app.title[0].value
    next(s for s in app.selectbox if s.label == "Location").set_value("HSR Layout")
    next(r for r in app.radio if r.label == "Predict for").set_value("A specific day & time")
    app.run()
    app.date_input[0].set_value(__import__("datetime").date(2026, 12, 1))
    app.time_input[0].set_value(__import__("datetime").time(8, 45))
    next(b for b in app.button if b.label == "Predict next location").click().run()
    assert not app.exception, app.exception
    names = [m.value for m in app.markdown if m.value.startswith("**1.")]
    assert names and "Embassy Tech Village (ORR)" in names[0]


def test_wrong_password(app):
    _login(app, "miheer", "nope")
    assert any("Wrong username" in e.value for e in app.error)


def test_admin_page(app):
    _login(app, "admin", "Admin@123")
    assert not app.exception, app.exception
    assert app.title[0].value == "Admin"
    assert any("Model comparison" in s.value for s in app.subheader)
