"""Flask web app: sign in, predict next location (typed or live GPS), admin panel.

Run:  python -m webapp.app   (then open http://127.0.0.1:5000)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import secrets
from collections import Counter
from functools import wraps
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request, session,
                   url_for)
from werkzeug.security import check_password_hash

from nextloc.locations import LOCATIONS, find_by_name, in_bangalore, nearest
from nextloc.predictor import Predictor

from . import db, seed

IST = ZoneInfo("Asia/Kolkata")
SNAP_RADIUS_KM = 3.0  # a GPS fix farther than this from every known place is rejected


def _secret_key() -> str:
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = db.ROOT / "instance" / "secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


def create_app(testing: bool = False) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY=_secret_key(), TESTING=testing,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    if not db.DB_PATH.exists():
        seed.seed()
    predictor = Predictor()

    # ---------- helpers ----------
    def conn():
        if "db" not in g:
            g.db = db.connect()
        return g.db

    @app.teardown_appcontext
    def _close(_exc):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    def current_user():
        uid = session.get("uid")
        return db.get_user_by_id(conn(), uid) if uid else None

    @app.context_processor
    def _inject():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return {"user": current_user(), "csrf_token": session["csrf"]}

    @app.before_request
    def _csrf():
        if request.method == "POST":
            token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not token or token != session.get("csrf"):
                abort(400, "Invalid or missing CSRF token")

    def login_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not current_user():
                return redirect(url_for("login", next=request.path))
            return fn(*a, **kw)
        return wrapper

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if current_user()["role"] != "admin":
                abort(403)
            return fn(*a, **kw)
        return wrapper

    def now_ist() -> dt.datetime:
        return dt.datetime.now(IST).replace(tzinfo=None, microsecond=0)

    def locations_json():
        return [{"id": l.id, "name": l.name, "category": l.category, "lat": l.lat, "lng": l.lng,
                 "area": l.area} for l in LOCATIONS]

    # ---------- auth ----------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            u = db.get_user(conn(), request.form.get("username", ""))
            if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
                session.clear()
                session["uid"] = u["id"]
                nxt = request.args.get("next", "")
                if not nxt.startswith("/") or nxt.startswith("//"):
                    nxt = url_for("admin") if u["role"] == "admin" else url_for("dashboard")
                return redirect(nxt)
            flash("Wrong username or password.", "error")
        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            name = request.form.get("full_name", "").strip()
            pw = request.form.get("password", "")
            if not username.isalnum() or not 3 <= len(username) <= 30:
                flash("Username: 3-30 letters or digits.", "error")
            elif not name:
                flash("Please enter your name.", "error")
            elif len(pw) < 8:
                flash("Password must be at least 8 characters.", "error")
            elif db.get_user(conn(), username):
                flash("That username is taken.", "error")
            else:
                uid = db.create_user(conn(), username, name, pw, "user")
                session.clear()
                session["uid"] = uid
                flash("Account created. Check in at a few places so predictions get personal.", "ok")
                return redirect(url_for("dashboard"))
        return render_template("register.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------- user pages ----------
    @app.route("/")
    @login_required
    def dashboard():
        u = current_user()
        last = db.last_visits(conn(), u["id"], 1)
        last_loc = LOCATIONS[last[0]["location_id"]] if last else None
        n_visits = conn().execute("SELECT COUNT(*) FROM visits WHERE user_id=?", (u["id"],)).fetchone()[0]
        return render_template("dashboard.html", locations=locations_json(), last_loc=last_loc,
                               n_visits=n_visits, model_name=predictor.model_name, target_user=None)

    @app.route("/history")
    @login_required
    def history():
        u = current_user()
        return render_template("history.html", **_history_context(u))

    def _history_context(u):
        rows = conn().execute("SELECT * FROM visits WHERE user_id=? ORDER BY arrival DESC LIMIT 200",
                              (u["id"],)).fetchall()
        all_locs = [r[0] for r in conn().execute("SELECT location_id FROM visits WHERE user_id=?", (u["id"],))]
        top = [(LOCATIONS[i], c) for i, c in Counter(all_locs).most_common(8)]
        visits = [{"name": LOCATIONS[r["location_id"]].name, "arrival": r["arrival"],
                   "departure": r["departure"] or "now", "source": r["source"]} for r in rows]
        return {"target": u, "visits": visits, "top": top, "total": len(all_locs)}

    # ---------- API ----------
    def _target_user_for_api(payload):
        u = current_user()
        wanted = payload.get("username")
        if wanted and wanted != u["username"]:
            if u["role"] != "admin":
                abort(403)
            t = db.get_user(conn(), wanted)
            if not t:
                abort(404)
            return t
        return u

    def _resolve_location(payload):
        """Returns (location, info dict) or raises ValueError with a user-facing message."""
        if payload.get("lat") is not None and payload.get("lng") is not None:
            lat, lng = float(payload["lat"]), float(payload["lng"])
            if not in_bangalore(lat, lng):
                raise ValueError("Your live location is outside Bangalore. This model only covers Bangalore.")
            loc, km = nearest(lat, lng)
            if km > SNAP_RADIUS_KM:
                raise ValueError(f"You are {km:.1f} km from the nearest place the model knows ({loc.name}). "
                                 "Pick your location from the list instead.")
            return loc, {"mode": "gps", "snapped_km": round(km, 2), "gps": [lat, lng]}
        if payload.get("location_id") is not None:
            lid = int(payload["location_id"])
            if not 0 <= lid < len(LOCATIONS):
                raise ValueError("Unknown location.")
            return LOCATIONS[lid], {"mode": "manual"}
        loc = find_by_name(str(payload.get("location", "")))
        if not loc:
            raise ValueError("Location not recognised. Choose one of the Bangalore places in the list.")
        return loc, {"mode": "manual"}

    @app.route("/api/predict", methods=["POST"])
    @login_required
    def api_predict():
        payload = request.get_json(silent=True) or {}
        target = _target_user_for_api(payload)
        try:
            loc, info = _resolve_location(payload)
        except (ValueError, TypeError) as e:
            return jsonify({"error": str(e)}), 400
        when = now_ist()
        if payload.get("when"):
            try:
                when = dt.datetime.fromisoformat(payload["when"])
            except ValueError:
                return jsonify({"error": "Bad date/time."}), 400
        # previous location = most recent recorded place that is not the current one
        prev = None
        for r in db.last_visits(conn(), target["id"], 2):
            if r["location_id"] != loc.id:
                prev = r["location_id"]
                break
        hist = db.history_df(conn(), target["id"])
        preds = predictor.top_k(target["username"], hist, loc.id, prev, when, k=3)
        conn().execute("INSERT INTO predictions (user_id, location_id, input_mode, predicted) VALUES (?,?,?,?)",
                       (target["id"], loc.id, info["mode"], json.dumps([p["id"] for p in preds])))
        conn().commit()
        return jsonify({
            "user": target["username"],
            "current": {"id": loc.id, "name": loc.name, "lat": loc.lat, "lng": loc.lng, **info},
            "previous": LOCATIONS[prev].name if prev is not None else None,
            "when": when.isoformat(sep=" "), "history_visits": int(len(hist)),
            "model": predictor.model_name, "predictions": preds,
        })

    @app.route("/api/checkin", methods=["POST"])
    @login_required
    def api_checkin():
        payload = request.get_json(silent=True) or {}
        try:
            loc, _ = _resolve_location(payload)
        except (ValueError, TypeError) as e:
            return jsonify({"error": str(e)}), 400
        db.check_in(conn(), current_user()["id"], loc.id, now_ist().isoformat(sep=" "))
        return jsonify({"ok": True, "location": loc.name})

    # ---------- admin ----------
    @app.route("/admin")
    @admin_required
    def admin():
        users = conn().execute("""
            SELECT u.*, COUNT(v.id) AS n_visits, MAX(v.arrival) AS last_seen
            FROM users u LEFT JOIN visits v ON v.user_id = u.id GROUP BY u.id ORDER BY u.id""").fetchall()
        n_pred = conn().execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
        return render_template("admin.html", users=users, metrics=predictor.metrics, n_pred=n_pred)

    @app.route("/admin/user/<username>")
    @admin_required
    def admin_user(username):
        t = db.get_user(conn(), username)
        if not t:
            abort(404)
        return render_template("admin_user.html", locations=locations_json(), **_history_context(t))

    @app.errorhandler(403)
    def _403(_e):
        return render_template("error.html", code=403, msg="Admins only."), 403

    @app.errorhandler(404)
    def _404(_e):
        return render_template("error.html", code=404, msg="Not found."), 404

    return app


if __name__ == "__main__":
    create_app().run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 5000)),
                     debug=bool(os.environ.get("FLASK_DEBUG")))
