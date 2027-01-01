"""Prediction logic shared by the Flask app and the Streamlit app."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from .locations import LOCATIONS, Location, find_by_name, in_bangalore, nearest

IST = ZoneInfo("Asia/Kolkata")
SNAP_RADIUS_KM = 3.0  # a GPS fix farther than this from every known place is rejected


def now_ist() -> dt.datetime:
    return dt.datetime.now(IST).replace(tzinfo=None, microsecond=0)


def resolve_location(lat=None, lng=None, location_id=None, name=None) -> tuple[Location, dict]:
    """Turn a GPS fix, a location id or a typed name into a known place.
    Raises ValueError with a message that can be shown to the user."""
    if lat is not None and lng is not None:
        lat, lng = float(lat), float(lng)
        if not in_bangalore(lat, lng):
            raise ValueError("Your live location is outside Bangalore. This model only covers Bangalore.")
        loc, km = nearest(lat, lng)
        if km > SNAP_RADIUS_KM:
            raise ValueError(f"You are {km:.1f} km from the nearest place the model knows ({loc.name}). "
                             "Pick your location from the list instead.")
        return loc, {"mode": "gps", "snapped_km": round(km, 2), "gps": [lat, lng]}
    if location_id is not None:
        lid = int(location_id)
        if not 0 <= lid < len(LOCATIONS):
            raise ValueError("Unknown location.")
        return LOCATIONS[lid], {"mode": "manual"}
    loc = find_by_name(str(name or ""))
    if not loc:
        raise ValueError("Location not recognised. Choose one of the Bangalore places in the list.")
    return loc, {"mode": "manual"}


def predict_for_user(conn, predictor, user_row, loc: Location, when: dt.datetime, k: int = 3) -> dict:
    """Top-k next places for a user standing at `loc` at time `when`, using their stored history."""
    from webapp import db  # local import: keeps nextloc importable without the web layer

    prev = None  # most recent recorded place that is not the current one
    for r in db.last_visits(conn, user_row["id"], 2):
        if r["location_id"] != loc.id:
            prev = r["location_id"]
            break
    hist = db.history_df(conn, user_row["id"])
    preds = predictor.top_k(user_row["username"], hist, loc.id, prev, when, k=k)
    return {"predictions": preds, "previous": LOCATIONS[prev].name if prev is not None else None,
            "history_visits": int(len(hist))}
