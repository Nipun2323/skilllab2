"""Google Maps base tiles through the official Map Tiles API.

Set GOOGLE_MAPS_API_KEY (Streamlit secret or environment variable) to a key with the
"Map Tiles API" enabled (needs a Google Cloud project with billing). Without a key the app
uses a free street map instead. Docs: https://developers.google.com/maps/documentation/tile/roadmap

The key is sent to the browser in tile URLs (that's how tile APIs work), so restrict it in
Google Cloud to the Map Tiles API and to your app's website address.
"""
from __future__ import annotations

import os

import requests

SESSION_URL = "https://tile.googleapis.com/v1/createSession"


def _setting(name: str) -> str | None:
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.environ.get(name)


def api_key() -> str | None:
    return _setting("GOOGLE_MAPS_API_KEY")


def carto_key() -> str | None:
    """Free CARTO Basemaps key (carto.com/basemaps/apikey) for the Google-like Voyager style."""
    return _setting("CARTO_API_KEY")


def tiles_url(key: str | None = None) -> tuple[str | None, str | None]:
    """Return (tile URL template, error). Session tokens last about two weeks; callers cache this."""
    key = key or api_key()
    if not key:
        return None, None
    try:
        r = requests.post(SESSION_URL, params={"key": key}, timeout=15,
                          json={"mapType": "roadmap", "language": "en-IN", "region": "IN", "scale": "scaleFactor1x",
                                "highDpi": False})
        if r.status_code != 200:
            return None, f"Google Map Tiles API returned {r.status_code}: {r.text[:200]}"
        session = r.json()["session"]
        return f"https://tile.googleapis.com/v1/2dtiles/{{z}}/{{x}}/{{y}}?session={session}&key={key}", None
    except Exception as e:
        return None, f"Google Map Tiles API unreachable: {e}"
