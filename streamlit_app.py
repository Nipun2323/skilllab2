"""NextStop Bangalore: Streamlit version of the web app.

Deploy on Streamlit Community Cloud with main file path: streamlit_app.py
Run locally:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from werkzeug.security import check_password_hash

from mapview import build_map
from nextloc.locations import LOCATIONS
from nextloc.predictor import Predictor
from nextloc.service import now_ist, predict_for_user, resolve_location
from webapp import db, seed

st.set_page_config(page_title="NextStop Bangalore", page_icon="📍", layout="wide")

LOC_NAMES = [l.name for l in LOCATIONS]


# ---------------------------------------------------------------- resources
@st.cache_resource
def load_predictor() -> Predictor:
    try:
        return Predictor()
    except Exception:  # model missing or pickled with an incompatible scikit-learn
        from nextloc import train
        with st.spinner("Training the model for this server (about a minute, first run only)…"):
            train.run(fast=True)
        return Predictor()


@st.cache_resource
def ensure_db(path: str) -> bool:  # keyed on the DB path
    seed.seed()  # idempotent: creates admin + Miheer only if missing
    return True


_CONN = None  # one SQLite connection per script run (reruns can happen on different threads)


def conn():
    global _CONN
    if _CONN is None:
        ensure_db(str(db.DB_PATH))
        _CONN = db.connect()
    return _CONN


def current_user():
    uid = st.session_state.get("uid")
    return db.get_user_by_id(conn(), uid) if uid else None


# ---------------------------------------------------------------- auth
def auth_page():
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.title("📍 NextStop Bangalore")
        st.caption("Predict where you're heading next in Bangalore.")
        sign_in, sign_up = st.tabs(["Sign in", "Create account"])
        with sign_in:
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                    u = db.get_user(conn(), username)
                    if u and check_password_hash(u["password_hash"], password):
                        st.session_state.uid = u["id"]
                        st.session_state.page = "Admin" if u["role"] == "admin" else "Predict"
                        st.rerun()
                    st.error("Wrong username or password.")
            with st.expander("Sample accounts"):
                st.markdown("| Role | Username | Password |\n|---|---|---|\n"
                            "| Admin | `admin` | `Admin@123` |\n| User (Miheer) | `miheer` | `Miheer@123` |")
        with sign_up:
            with st.form("register"):
                name = st.text_input("Full name")
                username = st.text_input("Username (3-30 letters or digits)")
                password = st.text_input("Password (min 8 characters)", type="password")
                if st.form_submit_button("Create account", type="primary", use_container_width=True):
                    username = username.strip().lower()
                    if not re.fullmatch(r"[a-z0-9]{3,30}", username):
                        st.error("Username: 3-30 letters or digits.")
                    elif not name.strip():
                        st.error("Please enter your name.")
                    elif len(password) < 8:
                        st.error("Password must be at least 8 characters.")
                    elif db.get_user(conn(), username):
                        st.error("That username is taken.")
                    else:
                        st.session_state.uid = db.create_user(conn(), username, name, password, "user")
                        st.session_state.page = "Predict"
                        st.rerun()


# ---------------------------------------------------------------- predict
def get_live_location():
    """Ask the browser for GPS via streamlit-js-eval. Returns (lat, lng, accuracy) or None."""
    from streamlit_js_eval import get_geolocation
    st.session_state.geo_try = st.session_state.get("geo_try", 0)
    label = "🔄 Refresh my location" if st.session_state.get("geo") else "📡 Get my location"
    if st.button(label):
        st.session_state.geo_try += 1
        st.session_state.pop("geo", None)
    if st.session_state.geo_try and "geo" not in st.session_state:
        res = get_geolocation(component_key=f"geo_{st.session_state.geo_try}")
        if res is None:
            st.info("Waiting for your browser… allow location access when it asks.")
            return None
        st.session_state.geo = res
    res = st.session_state.get("geo")
    if not res:
        st.caption("Your browser will ask for permission. The fix is snapped to the nearest known place (within 3 km).")
        return None
    if "error" in res:
        msg = "Permission denied. Allow location access, or enter your location instead." \
            if res["error"].get("code") == 1 else f"Couldn't get your location: {res['error'].get('message')}"
        st.error(msg)
        return None
    c = res["coords"]
    st.success(f"Got it: {c['latitude']:.5f}, {c['longitude']:.5f} (±{round(c['accuracy'] or 0)} m)")
    return c["latitude"], c["longitude"], c.get("accuracy")


def visit_list(uid: int) -> list[dict]:
    rows = conn().execute("SELECT location_id, arrival FROM visits WHERE user_id=? ORDER BY arrival", (uid,))
    return [dict(r) for r in rows]


def show_map(visits, current=None, info=None, preds=None, key="map"):
    st_folium(build_map(visits, current, info, preds), key=key, height=480, use_container_width=True,
              returned_objects=[])


def predict_page(user):
    target = user
    if user["role"] == "admin":
        others = [r["username"] for r in conn().execute("SELECT username FROM users ORDER BY id")]
        default = others.index("miheer") if "miheer" in others else 0
        who = st.selectbox("Predict for user", others, index=default)
        target = db.get_user(conn(), who)

    n_visits = conn().execute("SELECT COUNT(*) FROM visits WHERE user_id=?", (target["id"],)).fetchone()[0]
    last = db.last_visits(conn(), target["id"], 1)
    st.title(f"Hi {user['full_name'].split()[0]}, where to next?" if target["id"] == user["id"]
             else f"Where will {target['full_name']} go next?")
    st.caption(f"Model: {load_predictor().model_name} · {n_visits} visits in history"
               + (f" · last check-in: **{LOCATIONS[last[0]['location_id']].name}**" if last else ""))
    if n_visits < 5:
        st.info("Little history so far, so predictions lean on what people in Bangalore usually do. "
                "Check in at the places you visit and they'll become personal.")

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Where are you now?")
        mode = st.radio("Location input", ["Enter location", "Use live location"], horizontal=True,
                        label_visibility="collapsed")
        gps = None
        name = None
        if mode == "Enter location":
            name = st.selectbox("Location", LOC_NAMES, index=None, placeholder="Start typing, e.g. Koramangala")
        else:
            gps = get_live_location()
        when_mode = st.radio("Predict for", ["Right now (IST)", "A specific day & time"], horizontal=True)
        when = now_ist()
        if when_mode != "Right now (IST)":
            d, t = st.columns(2)
            day = d.date_input("Day", when.date())
            tm = t.time_input("Time", when.time().replace(second=0), step=dt.timedelta(minutes=15))
            when = dt.datetime.combine(day, tm)
        b1, b2 = st.columns(2)
        go = b1.button("Predict next location", type="primary", use_container_width=True)
        checkin = target["id"] == user["id"] and b2.button("Check in here", use_container_width=True)

    def resolve():
        if gps:
            loc, info = resolve_location(lat=gps[0], lng=gps[1])
            info["accuracy"] = gps[2]
            return loc, info
        if mode == "Use live location":
            raise ValueError("Click “Get my location” first.")
        if not name:
            raise ValueError("Choose your current location.")
        return resolve_location(name=name)

    if checkin:
        try:
            loc, _ = resolve()
            db.check_in(conn(), user["id"], loc.id, now_ist().isoformat(sep=" "))
            left.success(f"Checked in at {loc.name}.")
        except ValueError as e:
            left.error(str(e))

    if go:
        try:
            loc, info = resolve()
            res = predict_for_user(conn(), load_predictor(), target, loc, when)
            conn().execute("INSERT INTO predictions (user_id, location_id, input_mode, predicted) VALUES (?,?,?,?)",
                           (target["id"], loc.id, info["mode"], json.dumps([p["id"] for p in res["predictions"]])))
            conn().commit()
            st.session_state.last_result = (loc, info, res, when, target["id"])
        except ValueError as e:
            left.error(str(e))
            st.session_state.pop("last_result", None)

    with right:
        st.subheader("Top 3 next locations")
        result = st.session_state.get("last_result")
        if not result or result[4] != target["id"]:
            st.caption("Enter a location or share your live location to see predictions.")
        else:
            loc, info, res, when, _ = result
            for i, p in enumerate(res["predictions"]):
                with st.container(border=True):
                    a, b = st.columns([3, 1])
                    a.markdown(f"**{i + 1}. {p['name']}**")
                    extra = f" · gone here {p['visits_from_here']}× from this spot" if p["visits_from_here"] else ""
                    a.caption(f"{p['area']} · {p['category'].replace('_', ' ')} · {p['distance_km']} km away{extra}")
                    b.markdown(f"<div style='text-align:right;font-size:1.5rem;font-weight:700;white-space:nowrap'>"
                               f"{p['probability']:.1%}</div>", unsafe_allow_html=True)
                    a.progress(min(1.0, max(0.02, p["probability"])))
            where = (f"live location → snapped to **{loc.name}** ({info['snapped_km']} km)"
                     if info["mode"] == "gps" else f"**{loc.name}**")
            st.caption(f"From {where} at {when:%Y-%m-%d %H:%M} IST"
                       + (f" · came from {res['previous']}" if res["previous"] else "")
                       + f" · {res['history_visits']} visits in history")
    st.subheader("Live map")
    st.caption("Your visited places, recent trail, current position and the predicted next places. "
               "Use the layer control (top right) to show or hide each one.")
    visits = visit_list(target["id"])
    result = st.session_state.get("last_result")
    if result and result[4] == target["id"]:
        loc, info, res, _, _ = result
        show_map(visits, loc, info, res["predictions"], key="map_pred")
    else:
        try:  # show where the user is even before they click Predict
            cur, cur_info = resolve() if (gps or name) else (None, None)
        except ValueError:
            cur, cur_info = None, None
        show_map(visits, cur, cur_info, key="map_pre")


# ---------------------------------------------------------------- history & admin
def history_view(target):
    rows = conn().execute("SELECT * FROM visits WHERE user_id=? ORDER BY arrival DESC", (target["id"],)).fetchall()
    st.subheader(f"{target['full_name']}'s visit history")
    st.caption(f"{len(rows)} visits recorded")
    if not rows:
        st.info("No visits yet.")
        return
    show_map(visit_list(target["id"]), key=f"map_hist_{target['id']}")
    a, b = st.columns([1, 2], gap="large")
    top = Counter(r["location_id"] for r in rows).most_common(8)
    a.markdown("**Most visited**")
    a.dataframe(pd.DataFrame([{"Place": LOCATIONS[i].name, "Visits": c} for i, c in top]),
                hide_index=True, use_container_width=True)
    b.markdown("**Recent visits**")
    b.dataframe(pd.DataFrame([{"Place": LOCATIONS[r["location_id"]].name, "Arrived": r["arrival"][:16],
                               "Left": (r["departure"] or "now")[:16], "Source": r["source"]} for r in rows[:200]]),
                hide_index=True, use_container_width=True, height=380)


def admin_page():
    st.title("Admin")
    users = conn().execute("""
        SELECT u.username, u.full_name, u.role, COUNT(v.id) AS visits, MAX(v.arrival) AS last_visit
        FROM users u LEFT JOIN visits v ON v.user_id = u.id GROUP BY u.id ORDER BY u.id""").fetchall()
    n_pred = conn().execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    st.caption(f"{len(users)} accounts · {n_pred} predictions served")
    st.subheader("Accounts")
    st.dataframe(pd.DataFrame([dict(u) for u in users]), hide_index=True, use_container_width=True)

    m = load_predictor().metrics
    if m:
        st.subheader("Model comparison")
        d = m["data"]
        st.caption(f"Trained {m['trained_at']} on {d['source']} data: {d['users']} users × {d['days']} days, "
                   f"{d['transitions']} transitions, {d['locations']} places in {m['city']}. Split: {d['split']}. "
                   f"Selected: **{m['selected']}** (best top-3 accuracy).")
        df = pd.DataFrame([{"Model": r["name"], "Top-1": r["top1"], "Top-3": r["top3"], "MRR": r["mrr"],
                            "Miheer top-3": r["miheer_top3"], "Fit time (s)": r["fit_seconds"]}
                           for r in m["results"]])
        st.dataframe(df.style.format({"Top-1": "{:.1%}", "Top-3": "{:.1%}", "MRR": "{:.3f}",
                                      "Miheer top-3": "{:.1%}"})
                     .apply(lambda r: ["background-color: #ecfdf3" if r["Model"] == m["selected"] else ""] * len(r),
                            axis=1),
                     hide_index=True, use_container_width=True)
        st.caption("The training data is simulated (no public Bangalore movement dataset exists), so these scores "
                   "measure how well each model learns the simulated routines, not accuracy on real people.")

    st.subheader("User history")
    who = st.selectbox("User", [u["username"] for u in users],
                       index=[u["username"] for u in users].index("miheer") if any(
                           u["username"] == "miheer" for u in users) else 0)
    history_view(db.get_user(conn(), who))


# ---------------------------------------------------------------- main
def main():
    user = current_user()
    if not user:
        auth_page()
        return
    pages = ["Predict", "My history"] + (["Admin"] if user["role"] == "admin" else [])
    with st.sidebar:
        st.markdown("## 📍 NextStop\nBangalore")
        st.write(f"Signed in as **{user['full_name']}**" + (" · `admin`" if user["role"] == "admin" else ""))
        page = st.radio("Go to", pages, key="page")
        if st.button("Sign out"):
            for k in ("uid", "last_result", "geo", "geo_try", "page"):
                st.session_state.pop(k, None)
            st.rerun()
    if page == "Predict":
        predict_page(user)
    elif page == "My history":
        history_view(user)
    elif page == "Admin" and user["role"] == "admin":
        admin_page()


main()
