"""Syncromove: Streamlit version of the web app.

Deploy on Streamlit Community Cloud with main file path: streamlit_app.py
Run locally:  streamlit run streamlit_app.py

Optional secrets (Streamlit Cloud → app → Settings → Secrets):
  GITHUB_TOKEN         save check-ins and location events to CSV files in the GitHub repo
  GITHUB_REPO          default "Nipun2323/skilllab2"
  GITHUB_DATA_BRANCH   default "live-data"
  GOOGLE_MAPS_API_KEY  use Google Maps as the base map (Map Tiles API)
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

import google_tiles
import ui_style as ui
from mapview import build_map
from nextloc.locations import LOCATIONS
from nextloc.predictor import Predictor
from nextloc.service import now_ist, predict_for_user, resolve_location
from webapp import db, ghsync, seed

st.set_page_config(page_title="Syncromove", page_icon="🌌", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

LOC_NAMES = [l.name for l in LOCATIONS]
REFRESH = "5s"  # how often live tables re-read the database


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
def github_store() -> ghsync.GitHubStore:
    return ghsync.GitHubStore()


@st.cache_resource
def ensure_db(path: str) -> int:  # keyed on the DB path
    seed.seed()  # idempotent: creates admin + Miheer only if missing
    c = db.connect()
    try:
        return ghsync.restore_into_db(github_store(), c)
    finally:
        c.close()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def google_tiles_url() -> tuple[str | None, str | None]:
    return google_tiles.tiles_url()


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


def visit_list(uid: int) -> list[dict]:
    rows = conn().execute("SELECT location_id, arrival FROM visits WHERE user_id=? ORDER BY arrival", (uid,))
    return [dict(r) for r in rows]


def show_map(visits, current=None, info=None, preds=None, key="map", height=520):
    url, _err = google_tiles_url()
    m = build_map(visits, current, info, preds, google_tiles_url=url, carto_key=google_tiles.carto_key())
    st_folium(m, key=key, height=height, center=m.ns_center, zoom=m.ns_zoom,
              use_container_width=True, returned_objects=[])


def save_checkin(user, loc, source: str) -> None:
    when = now_ist().isoformat(sep=" ")
    db.check_in(conn(), user["id"], loc.id, when, source)
    github_store().append("visits", {"username": user["username"], "location_id": loc.id, "location": loc.name,
                                     "lat": loc.lat, "lng": loc.lng, "arrival": when, "source": source})


# ---------------------------------------------------------------- auth
def auth_page():
    st.write("")
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        st.markdown(f"""
        <div class="sm-auth">
          <div class="art">{ui.skyline_svg()}</div>
          <div style="position:relative">
            <div class="sm-brand">{ui.LOGO}Syncromove</div>
            <span class="sm-eyebrow">✦ Shape your routine</span>
            <h1>Built for the<br>way you move.</h1>
            <p>Syncromove learns your routine in Bangalore and predicts the three places you're most
               likely to head to next, from a typed location or your live position.</p>
            <div class="sm-feature"><i>📍</i>Type a place or share your live location</div>
            <div class="sm-feature"><i>🧠</i>Personal predictions from your own history</div>
            <div class="sm-feature"><i>🗺️</i>Live map of where you've been and where you're heading</div>
          </div>
        </div>""", unsafe_allow_html=True)
    with right:
        st.markdown(ui.section("Welcome back", "Sign in to see where you're heading next."), unsafe_allow_html=True)
        sign_in, sign_up = st.tabs(["Sign in", "Create account"])
        with sign_in:
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in  →", type="primary", width="stretch"):
                    u = db.get_user(conn(), username)
                    if u and check_password_hash(u["password_hash"], password):
                        st.session_state.uid = u["id"]
                        st.session_state.page = "Admin" if u["role"] == "admin" else "Predict"
                        st.rerun()
                    st.error("Wrong username or password.")
            with st.expander("Sample accounts"):
                st.dataframe(pd.DataFrame([["Admin", "admin", "Admin@123"], ["User (Miheer)", "miheer", "Miheer@123"]],
                                          columns=["Role", "Username", "Password"]), hide_index=True,
                             width="stretch")
        with sign_up:
            with st.form("register"):
                name = st.text_input("Full name")
                username = st.text_input("Username (3-30 letters or digits)")
                password = st.text_input("Password (min 8 characters)", type="password")
                if st.form_submit_button("Create account  →", type="primary", width="stretch"):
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
                        uid = db.create_user(conn(), username, name, password, "user")
                        u = db.get_user_by_id(conn(), uid)
                        github_store().append("users", {k: u[k] for k in
                                                        ("username", "full_name", "role", "password_hash", "created_at")})
                        st.session_state.uid = uid
                        st.session_state.page = "Predict"
                        st.rerun()


# ---------------------------------------------------------------- predict
def get_live_location():
    """Ask the browser for GPS via streamlit-js-eval. Returns (lat, lng, accuracy) or None."""
    from streamlit_js_eval import get_geolocation
    st.session_state.geo_try = st.session_state.get("geo_try", 0)
    label = "🔄 Refresh my location" if st.session_state.get("geo") else "📡 Share my live location"
    if st.button(label, width="stretch"):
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
        st.caption("Your browser will ask for permission. Your position is matched to the nearest known "
                   "Bangalore place (within 3 km).")
        return None
    if "error" in res:
        msg = "Permission denied. Allow location access, or enter your location instead." \
            if res["error"].get("code") == 1 else f"Couldn't get your location: {res['error'].get('message')}"
        st.error(msg)
        return None
    c = res["coords"]
    st.success(f"Location received (±{round(c['accuracy'] or 0)} m)")
    return c["latitude"], c["longitude"], c.get("accuracy")


def user_stats(uid: int):
    rows = conn().execute("SELECT location_id, arrival FROM visits WHERE user_id=? ORDER BY arrival", (uid,)).fetchall()
    counts = Counter(r["location_id"] for r in rows)
    return rows, counts


def predict_page(user):
    target = user
    if user["role"] == "admin":
        others = [r["username"] for r in conn().execute("SELECT username FROM users ORDER BY id")]
        default = others.index("miheer") if "miheer" in others else 0
        who = st.selectbox("Predict for user", others, index=default)
        target = db.get_user(conn(), who)

    rows, counts = user_stats(target["id"])
    top = [LOCATIONS[i].name for i, _ in counts.most_common(2)]
    me = target["id"] == user["id"]
    st.markdown(ui.hero(f"Hi {user['full_name'].split()[0]}, where to next?" if me
                        else f"Where will {target['full_name']} go next?",
                        "Tell Syncromove where you are. It ranks the three places you're most likely to head to next.",
                        [f"🧠 {load_predictor().model_name}", f"📍 {len(rows)} visits", f"🗺️ {len(counts)} places"]
                        + ([f"⭐ Most visited: {', '.join(top)}"] if top else []),
                        accent="where to next?" if me else "go next?"), unsafe_allow_html=True)
    if len(rows) < 5:
        st.info("Little history so far, so predictions lean on what people in Bangalore usually do. "
                "Check in at the places you visit and they'll become personal.")

    left, right = st.columns([1, 1.15], gap="large")
    with left:
        with st.container(border=True):
            st.markdown(ui.section("Where are you now?"), unsafe_allow_html=True)
            mode = st.segmented_control("Location input", ["✍️ Enter location", "📡 Live location"],
                                        default="✍️ Enter location", label_visibility="collapsed") \
                or "✍️ Enter location"
            gps = None
            name = None
            if mode == "✍️ Enter location":
                name = st.selectbox("Location", LOC_NAMES, index=None, placeholder="Start typing, e.g. BMSCE")
            else:
                gps = get_live_location()
            when_mode = st.radio("Predict for", ["Right now (IST)", "Pick a day & time"], horizontal=True)
            when = now_ist()
            if when_mode != "Right now (IST)":
                d, t = st.columns(2)
                day = d.date_input("Day", when.date())
                tm = t.time_input("Time", when.time().replace(second=0), step=dt.timedelta(minutes=15))
                when = dt.datetime.combine(day, tm)
            save = me and st.toggle("Save this location to my history", value=True,
                                    help="Adds a check-in, so your predictions and the saved data stay up to date.")
            go = st.button("Predict my next location  →", type="primary", width="stretch")

    def resolve():
        if gps:
            loc, info = resolve_location(lat=gps[0], lng=gps[1])
            info["accuracy"] = gps[2]
            return loc, info
        if mode != "✍️ Enter location":
            raise ValueError("Click “Share my live location” first.")
        if not name:
            raise ValueError("Choose your current location.")
        return resolve_location(name=name)

    if go:
        try:
            loc, info = resolve()
            res = predict_for_user(conn(), load_predictor(), target, loc, when)
            preds = res["predictions"]
            conn().execute("INSERT INTO predictions (user_id, location_id, input_mode, predicted) VALUES (?,?,?,?)",
                           (target["id"], loc.id, info["mode"], json.dumps([p["id"] for p in preds])))
            conn().commit()
            event = {"time": now_ist().isoformat(sep=" "), "username": target["username"],
                     "input": "live GPS" if info["mode"] == "gps" else "typed", "location": loc.name,
                     "snapped_km": info.get("snapped_km", "")}
            for i, p in enumerate(preds, 1):
                event[f"pred_{i}"], event[f"p_{i}"] = p["name"], round(p["probability"], 4)
            github_store().append("events", event)
            if save:  # after predicting, so the prediction uses the history *before* this check-in
                save_checkin(user, loc, "live GPS" if info["mode"] == "gps" else "typed")
            st.session_state.last_result = (loc, info, res, when, target["id"])
            st.toast(f"Top pick: **{preds[0]['name']}** ({preds[0]['probability']:.0%})", icon="🔮")
            if save:
                st.toast(f"Saved: you're at {loc.name}" + (" · syncing to GitHub" if github_store().enabled else ""),
                         icon="📍")
        except ValueError as e:
            left.error(str(e))
            st.session_state.pop("last_result", None)

    with right:
        st.markdown(ui.section("Top 3 next locations"), unsafe_allow_html=True)
        result = st.session_state.get("last_result")
        if not result or result[4] != target["id"]:
            st.markdown(ui.empty("🔮", "No prediction yet",
                                 "Enter a location or share your live location, then press Predict."),
                        unsafe_allow_html=True)
        else:
            loc, info, res, when, _ = result
            st.markdown(ui.predictions(res["predictions"]), unsafe_allow_html=True)
            where = (f"live location → matched to {loc.name} ({info['snapped_km']} km away)"
                     if info["mode"] == "gps" else loc.name)
            st.caption(f"From {where} · {when:%a %d %b %Y, %H:%M} IST"
                       + (f" · came from {res['previous']}" if res["previous"] else "")
                       + f" · based on {res['history_visits']} past visits")
            if st.button("ℹ️ Why these places?", key="why"):
                why_dialog(target, loc, res, when)
        github_panel()

    st.markdown(ui.section("Live map"), unsafe_allow_html=True)
    st.caption("Visited places (bigger = more visits), your position and the predicted next stops. "
               "Switch layers on or off at the top right; ⛶ opens full screen.")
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


@st.fragment(run_every="3s")
def github_panel():
    """Shows, live, whether the last location was written to GitHub, with links to the file and the commit."""
    store = github_store()
    stt = store.status
    st.markdown(ui.section("Saved to GitHub", "Every location you add is appended to a CSV in the repo.",
                           live=store.enabled), unsafe_allow_html=True)
    if not store.enabled:
        st.markdown(ui.gh_card("off", "GitHub saving is off",
                               "Locations are only kept on this server. Add a GITHUB_TOKEN secret to save them "
                               "to the repo; they will appear in the file below within seconds.",
                               [("visits.csv (after setup)", store.file_url("visits"))]), unsafe_allow_html=True)
        with st.expander("How to turn it on (2 minutes)"):
            st.markdown(
                "1. On GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → "
                "Generate new token**. Repository access: **Only select repositories → skilllab2**. "
                "Permissions: **Contents → Read and write**.\n"
                "2. In Streamlit Cloud: your app → **⋮ → Settings → Secrets**, paste "
                "`GITHUB_TOKEN = \"github_pat_...\"` and save. The app restarts.\n"
                "3. Add a location here. It shows up in `data/live/visits.csv` on the **live-data** branch.")
        return
    links = [("visits.csv", store.file_url("visits")), ("location_events.csv", store.file_url("events")),
             ("All data commits", store.commits_url)]
    if stt.pending:
        st.markdown(ui.gh_card("sync", f"Committing {stt.pending} row(s) to GitHub…",
                               f"Branch {store.branch} · {store.repo}", links), unsafe_allow_html=True)
    elif stt.last_error:
        st.markdown(ui.gh_card("err", "Last save failed", stt.last_error, links), unsafe_allow_html=True)
    elif stt.last_commit_url:
        st.markdown(ui.gh_card("ok", f"Saved to GitHub at {stt.last_ok}",
                               f"{stt.written} row(s) written this session · last file: {stt.last_file}",
                               [("View this commit", stt.last_commit_url)] + links), unsafe_allow_html=True)
    else:
        st.markdown(ui.gh_card("ok", "Connected to GitHub", f"Branch {store.branch} · {store.repo} · "
                               "add a location and its commit appears here.", links), unsafe_allow_html=True)


@st.dialog("Why these places?")
def why_dialog(target, loc, res, when):
    """Pop-up explaining a prediction from the user's own history."""
    rows = conn().execute("SELECT location_id FROM visits WHERE user_id=? ORDER BY arrival", (target["id"],)).fetchall()
    seq = [r["location_id"] for r in rows]
    after = Counter(b for a, b in zip(seq, seq[1:]) if a == loc.id)
    total = sum(after.values())
    st.markdown(f"**{load_predictor().model_name}** looked at where you are (**{loc.name}**), the time "
                f"(**{when:%A %H:%M}**), where you came from, and {target['full_name'].split()[0]}'s own history.")
    for i, p in enumerate(res["predictions"], 1):
        n = after.get(p["id"], 0)
        habit = (f"you went here next **{n} of {total}** times you left {loc.name}" if total
                 else "no trips from here in your history yet, so this leans on what people in Bangalore do")
        st.markdown(f"**{i}. {p['name']}** · {p['probability']:.0%}  \n{habit}; {p['distance_km']} km away.")
    st.caption("Probabilities are the model's estimate for this day and time; they add up to 100% across all 45 places.")


# ---------------------------------------------------------------- tables
def fit_height(n_rows: int, max_px: int = 400) -> int:
    """Table height that fits its rows (no empty filler rows), capped at max_px."""
    return min(max_px, 38 + 35 * max(n_rows, 1))


def places_table(uid: int) -> pd.DataFrame:
    rows = conn().execute("""SELECT location_id, COUNT(*) AS n, MAX(arrival) AS last
                             FROM visits WHERE user_id=? GROUP BY location_id ORDER BY n DESC""", (uid,)).fetchall()
    total = sum(r["n"] for r in rows) or 1
    return pd.DataFrame([{"Place": LOCATIONS[r["location_id"]].name, "Area": LOCATIONS[r["location_id"]].area,
                          "Type": LOCATIONS[r["location_id"]].category.replace("_", " ").title(),
                          "Visits": r["n"], "Share": r["n"] / total,
                          "Last visit": pd.to_datetime(r["last"])} for r in rows])


def visits_table(uid: int, limit: int = 300) -> pd.DataFrame:
    rows = conn().execute("SELECT * FROM visits WHERE user_id=? ORDER BY arrival DESC LIMIT ?", (uid, limit)).fetchall()
    out = []
    for r in rows:
        a = pd.to_datetime(r["arrival"])
        d = pd.to_datetime(r["departure"]) if r["departure"] else None
        out.append({"Place": LOCATIONS[r["location_id"]].name, "Arrived": a, "Left": d,
                    "Stayed (h)": round((d - a).total_seconds() / 3600, 1) if d is not None else None,
                    "Source": {"sample": "📦 sample data", "checkin": "📍 check-in"}.get(r["source"], f"📍 {r['source']}")})
    return pd.DataFrame(out)


PLACES_CFG = {
    "Visits": st.column_config.NumberColumn(format="%d"),
    "Share": st.column_config.ProgressColumn("Share of visits", format="percent", min_value=0, max_value=1),
    "Last visit": st.column_config.DatetimeColumn(format="D MMM YYYY, HH:mm"),
}
VISITS_CFG = {
    "Arrived": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
    "Left": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
    "Stayed (h)": st.column_config.NumberColumn(format="%.1f h"),
}


def history_view(target, key: str):
    rows, counts = user_stats(target["id"])
    if not rows:
        st.info("No visits yet. Check in from the Predict page.")
        return
    first, last = rows[0]["arrival"][:10], rows[-1]["arrival"][:16]
    st.markdown(ui.tiles([("Visits", f"{len(rows)}", f"since {first}"),
                          ("Places", f"{len(counts)}", "distinct locations"),
                          ("Last check-in", last[11:], LOCATIONS[rows[-1]["location_id"]].name + " · " + last[:10])]),
                unsafe_allow_html=True)
    st.markdown(ui.section("Most visited", "Your top places as stops on one route; bigger stop = more visits."),
                unsafe_allow_html=True)
    st.markdown(ui.journey([(LOCATIONS[i].name, c) for i, c in counts.most_common(6)]), unsafe_allow_html=True)
    show_map(visit_list(target["id"]), key=f"map_hist_{key}", height=440)

    @st.fragment(run_every=REFRESH)
    def live_tables():
        st.markdown(ui.section("Places", live=True), unsafe_allow_html=True)
        places = places_table(target["id"])
        st.dataframe(places, hide_index=True, width="stretch", column_config=PLACES_CFG,
                     height=fit_height(len(places), 320))
        st.markdown(ui.section("Visit log", live=True), unsafe_allow_html=True)
        st.dataframe(visits_table(target["id"]), hide_index=True, width="stretch",
                     column_config=VISITS_CFG, height=380)
    live_tables()


def my_history_page(user):
    st.markdown(ui.hero(f"{user['full_name']}'s history", "Everywhere you've checked in, updated live.",
                        eyebrow="Your journey", accent="history"),
                unsafe_allow_html=True)
    history_view(user, "me")


# ---------------------------------------------------------------- admin
def selected_top3() -> float:
    m = load_predictor().metrics
    return next((r["top3"] for r in m.get("results", []) if r["name"] == m.get("selected")), 0.0)


def admin_page():
    st.markdown(ui.hero("Admin dashboard", "Accounts, live activity, model performance and saved data.",
                        eyebrow="Control room", accent="dashboard"),
                unsafe_allow_html=True)
    store = github_store()

    @st.fragment(run_every=REFRESH)
    def overview():
        n_users = conn().execute("SELECT COUNT(*) FROM users").fetchone()[0]
        n_visits = conn().execute("SELECT COUNT(*) FROM visits").fetchone()[0]
        n_pred = conn().execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
        today = now_ist().date().isoformat()
        n_today = conn().execute("SELECT COUNT(*) FROM predictions WHERE date(created_at, '+330 minutes') = ?",
                                 (today,)).fetchone()[0]
        sync = "On" if store.enabled else "Off"
        sync_sub = (f"{store.status.written} rows saved" + (f", {store.status.pending} pending" if store.status.pending else "")
                    if store.enabled else "set GITHUB_TOKEN")
        st.markdown(ui.tiles([("Accounts", str(n_users), "users + admins"), ("Visits", f"{n_visits:,}", "all users"),
                              ("Predictions", f"{n_pred:,}", f"{n_today} today"),
                              ("Model top-3 accuracy", f"{selected_top3():.1%}", load_predictor().model_name),
                              ("GitHub sync", sync, sync_sub)]), unsafe_allow_html=True)
    overview()

    t_activity, t_accounts, t_model, t_users, t_data = st.tabs(
        ["⚡ Live activity", "👥 Accounts", "📊 Model", "🧭 User history", "💾 Saved data"])

    with t_activity:
        @st.fragment(run_every=REFRESH)
        def activity():
            st.markdown(ui.section("Latest predictions", live=True), unsafe_allow_html=True)
            rows = conn().execute("""SELECT p.created_at, u.username, p.location_id, p.input_mode, p.predicted
                                     FROM predictions p JOIN users u ON u.id = p.user_id
                                     ORDER BY p.id DESC LIMIT 100""").fetchall()
            if not rows:
                st.markdown(ui.empty("⚡", "No predictions yet", "They appear here the moment someone asks."),
                            unsafe_allow_html=True)
            else:
                df = pd.DataFrame([{
                    "When (IST)": pd.to_datetime(r["created_at"]) + pd.Timedelta(minutes=330),
                    "User": r["username"], "From": LOCATIONS[r["location_id"]].name,
                    "Input": "📡 live GPS" if r["input_mode"] == "gps" else "✍️ typed",
                    "Predicted (top 3)": " → ".join(LOCATIONS[i].name for i in json.loads(r["predicted"]))}
                    for r in rows])
                st.dataframe(df, hide_index=True, width="stretch", height=fit_height(len(df), 360), column_config={
                    "When (IST)": st.column_config.DatetimeColumn(format="D MMM, HH:mm:ss")})
            st.markdown(ui.section("Latest check-ins", live=True), unsafe_allow_html=True)
            rows = conn().execute("""SELECT v.arrival, u.username, v.location_id, v.source FROM visits v
                                     JOIN users u ON u.id = v.user_id WHERE v.source != 'sample'
                                     ORDER BY v.id DESC LIMIT 100""").fetchall()
            if not rows:
                st.caption("No check-ins yet (sample data isn't listed here).")
            else:
                st.dataframe(pd.DataFrame([{"When (IST)": pd.to_datetime(r["arrival"]), "User": r["username"],
                                            "Place": LOCATIONS[r["location_id"]].name, "Source": r["source"]}
                                           for r in rows]),
                             hide_index=True, width="stretch", height=fit_height(len(rows), 280), column_config={
                                 "When (IST)": st.column_config.DatetimeColumn(format="D MMM, HH:mm:ss")})
        activity()

    with t_accounts:
        @st.fragment(run_every=REFRESH)
        def accounts():
            users = conn().execute("""
                SELECT u.username, u.full_name, u.role, u.created_at, COUNT(v.id) AS visits, MAX(v.arrival) AS last_visit
                FROM users u LEFT JOIN visits v ON v.user_id = u.id GROUP BY u.id ORDER BY u.id""").fetchall()
            df = pd.DataFrame([{"Username": u["username"], "Name": u["full_name"],
                                "Role": "🛡️ admin" if u["role"] == "admin" else "👤 user", "Visits": u["visits"],
                                "Last visit": pd.to_datetime(u["last_visit"]) if u["last_visit"] else None,
                                "Joined (UTC)": pd.to_datetime(u["created_at"])} for u in users])
            st.markdown(ui.section("Accounts", live=True), unsafe_allow_html=True)
            st.dataframe(df, hide_index=True, width="stretch", column_config={
                "Visits": st.column_config.NumberColumn(format="%d"),
                "Last visit": st.column_config.DatetimeColumn(format="D MMM YYYY, HH:mm"),
                "Joined (UTC)": st.column_config.DatetimeColumn(format="D MMM YYYY, HH:mm")})
        accounts()

    with t_model:
        m = load_predictor().metrics
        if m:
            d = m["data"]
            best = next(r for r in m["results"] if r["name"] == m["selected"])
            st.markdown(ui.tiles([("Top-3 accuracy", f"{best['top3']:.1%}", m["selected"].split(" (")[0] + " · selected"),
                                  ("Training data", f"{d['users']} × {d['days']}", "users × days (simulated)"),
                                  ("Transitions", f"{d['transitions']:,}", f"{d['train']:,} train / {d['test']:,} test"),
                                  ("Places", str(d["locations"]), m["city"])]), unsafe_allow_html=True)
            df = pd.DataFrame([{"Model": ("⭐ " if r["name"] == m["selected"] else "") + r["name"],
                                "Top-1": r["top1"], "Top-3": r["top3"], "MRR": r["mrr"],
                                "Miheer top-3": r["miheer_top3"], "Fit time (s)": r["fit_seconds"]}
                               for r in sorted(m["results"], key=lambda r: -r["top3"])])
            st.dataframe(df, hide_index=True, width="stretch", column_config={
                "Top-1": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                "Top-3": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                "MRR": st.column_config.NumberColumn(format="%.3f"),
                "Miheer top-3": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                "Fit time (s)": st.column_config.NumberColumn(format="%.1f s")})
            st.caption(f"Split: {d['split']}. The training data is simulated (no public Bangalore movement dataset "
                       "exists), so these scores measure how well each model learns the simulated routines, not "
                       "accuracy on real people.")

    with t_users:
        names = [r["username"] for r in conn().execute("SELECT username FROM users ORDER BY id")]
        who = st.selectbox("User", names, index=names.index("miheer") if "miheer" in names else 0)
        history_view(db.get_user(conn(), who), f"admin_{who}")

    with t_data:
        st.markdown(ui.section("Data saved to GitHub"), unsafe_allow_html=True)
        if store.enabled:
            st.success(f"Saving to **{store.repo}**, branch **{store.branch}**, folder `data/live/`.")
            st.link_button("Open the data files on GitHub ↗", store.web_url)
            st.markdown("- `visits.csv`: every check-in (typed or live location)\n"
                        "- `location_events.csv`: every location entered for a prediction, with the top-3 result\n"
                        + ("- `users.csv`: accounts (the repo is private)" if store.status.private_repo else
                           "- Accounts are **not** saved because the repo is public (they contain password hashes). "
                           "Make the repo private to save them too."))
            if store.status.last_error:
                st.error(f"Last error: {store.status.last_error}")
            if store.status.log:
                st.code("\n".join(reversed(store.status.log)), language=None)
        else:
            st.warning(store.status.reason)
            st.markdown("Add a `GITHUB_TOKEN` secret (a fine-grained token with **Contents: read and write** on "
                        "this repo) in Streamlit Cloud → your app → **Settings → Secrets**. See the README.")
        _, gerr = google_tiles_url()
        st.markdown(ui.section("Base map"), unsafe_allow_html=True)
        if google_tiles.api_key() and not gerr:
            st.success("Google Maps base map is on.")
        elif gerr:
            st.error(gerr)
        elif google_tiles.carto_key():
            st.success("Voyager base map (Google-like style, by CARTO) is on.")
        else:
            st.info("Using the free Esri street map. For a Google-Maps look add a free `CARTO_API_KEY` "
                    "(carto.com/basemaps/apikey), or a `GOOGLE_MAPS_API_KEY` for Google Maps itself.")


# ---------------------------------------------------------------- main
def main():
    user = current_user()
    if not user:
        auth_page()
        return
    pages = ["Predict", "My history"] + (["Admin"] if user["role"] == "admin" else [])
    if st.session_state.get("page") not in pages:
        st.session_state.page = pages[0]
    with st.sidebar:
        st.markdown(f'<div class="sm-brand">{ui.LOGO}Syncromove</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="sm-user">Signed in as<br><b>{ui.esc(user["full_name"])}</b>'
                    f'{" · admin" if user["role"] == "admin" else ""}</div>', unsafe_allow_html=True)
        page = st.radio("Go to", pages, key="page",
                        format_func=lambda p: {"Predict": "🔮  Predict", "My history": "🧭  My history",
                                               "Admin": "🛡️  Admin"}[p])
        st.write("")
        if st.button("Sign out", width="stretch"):
            for k in ("uid", "last_result", "geo", "geo_try", "page"):
                st.session_state.pop(k, None)
            st.rerun()
        store = github_store()
        if store.enabled:
            st.markdown(f"💾 Saving to GitHub · [open live data ↗]({store.web_url})")
        else:
            st.caption("💾 Saved on this server only (GitHub saving off)")
    if page == "Predict":
        predict_page(user)
    elif page == "My history":
        my_history_page(user)
    elif page == "Admin" and user["role"] == "admin":
        admin_page()


main()
