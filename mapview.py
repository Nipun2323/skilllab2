"""Interactive Leaflet map (via folium) for the Streamlit app.

Base map, first available wins:
  1. Google Maps roadmap (official Map Tiles API) when GOOGLE_MAPS_API_KEY is set
  2. CARTO Voyager, a Google-like style, when CARTO_API_KEY is set (free key: carto.com/basemaps/apikey)
  3. Esri World Street Map (no key)
OpenStreetMap is always offered as an alternative in the layer control.

Layers (toggle with the control in the top-right corner):
  * Visited places: every place in the user's history, sized by visit count
  * Recent trail: the user's last visits in order
  * You are here: the current place, plus the GPS point and accuracy circle when live location is used
  * Predicted next: the top-3 predictions as numbered pins linked to the current place
"""
from __future__ import annotations

import math
from collections import Counter

import folium
from branca.element import MacroElement, Template
from folium.plugins import Fullscreen

from nextloc.locations import LOCATIONS

BANGALORE = (12.9716, 77.5946)
RANK_COLORS = ["#8b5cf6", "#ec4899", "#06b6d4"]  # violet, pink, cyan (same as the app)
VISITED_COLOR = "#6366f1"
YOU_COLOR = "#f43f5e"

_CSS = """
{% macro header(this, kwargs) %}
<style>
  .ns-pin { position: relative; width: 34px; height: 34px; }
  .ns-pin .b { position: absolute; inset: 0; border-radius: 50% 50% 50% 0; transform: rotate(-45deg);
               border: 3px solid #fff; box-shadow: 0 3px 8px rgba(0,0,0,.35); }
  .ns-pin .n { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
               color: #fff; font: 700 14px/1 system-ui, -apple-system, Segoe UI, sans-serif; padding-bottom: 2px; }
  .ns-you { position: relative; width: 22px; height: 22px; }
  .ns-you .dot { position: absolute; inset: 3px; border-radius: 50%; background: """ + YOU_COLOR + """;
                 border: 3px solid #fff; box-shadow: 0 1px 6px rgba(0,0,0,.4); }
  .ns-you .ring { position: absolute; inset: -10px; border-radius: 50%; background: rgba(244,63,94,.25);
                  animation: nsPulse 1.8s ease-out infinite; }
  @keyframes nsPulse { 0% { transform: scale(.4); opacity: 1 } 100% { transform: scale(1.4); opacity: 0 } }
  .leaflet-tooltip.ns-label { background: #fff; border: 0; border-radius: 8px; padding: 4px 9px;
        box-shadow: 0 2px 8px rgba(0,0,0,.18); font: 600 12.5px system-ui, -apple-system, Segoe UI, sans-serif;
        color: #111827; }
  .leaflet-tooltip.ns-label:before { display: none; }
  .leaflet-control-layers { border-radius: 10px !important; border: 0 !important;
        box-shadow: 0 2px 10px rgba(0,0,0,.18) !important; font: 13px system-ui, sans-serif; }
  .ns-legend { background: #fff; padding: 10px 12px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,.18);
        font: 12.5px/1.7 system-ui, -apple-system, Segoe UI, sans-serif; color: #111827; }
  .ns-legend i { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px;
        vertical-align: -1px; }
</style>
{% endmacro %}
{% macro html(this, kwargs) %}
<div class="ns-legend" style="position:absolute; bottom:26px; left:12px; z-index:9999;">
  <div><i style="background:""" + YOU_COLOR + """"></i>You are here</div>
  <div><i style="background:#8b5cf6"></i><i style="background:#ec4899"></i><i style="background:#06b6d4"></i>Predicted 1 · 2 · 3</div>
  <div><i style="background:""" + VISITED_COLOR + """;opacity:.55"></i>Visited (size = visits)</div>
</div>
{% endmacro %}
"""


def _label(text: str, direction: str = "right", offset=(12, 0)) -> folium.Tooltip:
    return folium.Tooltip(text, permanent=True, direction=direction, offset=offset, class_name="ns-label")


def build_map(visits: list[dict], current=None, info: dict | None = None, preds: list[dict] | None = None,
              trail_len: int = 8, google_tiles_url: str | None = None, carto_key: str | None = None) -> folium.Map:
    """visits: [{'location_id', 'arrival'}] oldest first. current: a Location or None.
    google_tiles_url: a Google Map Tiles API URL template (see google_tiles.py), or None."""
    m = folium.Map(location=BANGALORE, zoom_start=12, tiles=None, control_scale=True, prefer_canvas=False)
    # Only the first base layer is shown; the others can be picked in the layer control.
    shown = False
    if google_tiles_url:
        folium.TileLayer(google_tiles_url, name="Google Maps", attr="Map data ©2026 Google",
                         max_zoom=21, show=True).add_to(m)
        shown = True
    if carto_key:
        folium.TileLayer(
            f"https://basemaps.cartocdn.com/rastertiles/voyager/{{z}}/{{x}}/{{y}}{{r}}.png?key={carto_key}",
            name="Voyager", attr="© OpenStreetMap contributors, © CARTO", max_zoom=20,
            show=not shown).add_to(m)
        shown = True
    folium.TileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        name="Street map", attr="Tiles © Esri — Esri, HERE, Garmin, © OpenStreetMap contributors",
        max_zoom=19, show=not shown).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)
    bounds: list[tuple[float, float]] = []
    focus: list[tuple[float, float]] = []

    if visits:
        counts = Counter(v["location_id"] for v in visits)
        last_seen = {v["location_id"]: v["arrival"] for v in visits}
        top = max(counts.values())
        visited = folium.FeatureGroup(name=f"Visited places ({len(counts)})")
        for lid, c in counts.most_common():
            loc = LOCATIONS[lid]
            folium.CircleMarker(
                (loc.lat, loc.lng), radius=6 + 14 * math.sqrt(c / top), color=VISITED_COLOR, weight=1.5,
                fill=True, fill_color=VISITED_COLOR, fill_opacity=0.35,
                tooltip=f"{loc.name}: {c} visit{'s' if c != 1 else ''}",
                popup=folium.Popup(f"<b>{loc.name}</b><br>{c} visits<br>Last: {str(last_seen[lid])[:16]}",
                                   max_width=240),
            ).add_to(visited)
        visited.add_to(m)
        focus = [(LOCATIONS[lid].lat, LOCATIONS[lid].lng) for lid, _ in counts.most_common(8)]

        trail = [LOCATIONS[v["location_id"]] for v in visits[-trail_len:]]
        if len(trail) > 1:
            fg = folium.FeatureGroup(name=f"Recent trail (last {len(trail)})", show=current is None)
            folium.PolyLine([(l.lat, l.lng) for l in trail], color=VISITED_COLOR, weight=3, opacity=0.75,
                            dash_array="2 8", line_cap="round").add_to(fg)
            for i, l in enumerate(trail, 1):
                folium.CircleMarker((l.lat, l.lng), radius=4, color=VISITED_COLOR, weight=2, fill=True,
                                    fill_color="#ffffff", fill_opacity=1,
                                    tooltip=f"Stop {i} of {len(trail)}: {l.name}").add_to(fg)
            fg.add_to(m)

    if current is not None:
        here = folium.FeatureGroup(name="You are here")
        gps = (info or {}).get("gps")
        if gps and (info or {}).get("accuracy"):
            folium.Circle(gps, radius=float(info["accuracy"]), color=YOU_COLOR, weight=1, fill=True,
                          fill_opacity=0.08, tooltip=f"GPS accuracy ±{round(info['accuracy'])} m").add_to(here)
        if gps:
            folium.CircleMarker(gps, radius=4, color=YOU_COLOR, fill=True, fill_opacity=1,
                                tooltip="Your GPS position").add_to(here)
            bounds.append(tuple(gps))
        folium.CircleMarker((current.lat, current.lng), radius=20, stroke=False, fill=True, fill_color=YOU_COLOR,
                            fill_opacity=0.18).add_to(here)  # halo
        folium.CircleMarker((current.lat, current.lng), radius=9, color="#ffffff", weight=3, fill=True,
                            fill_color=YOU_COLOR, fill_opacity=1,
                            tooltip=_label(f"You · {current.name}", "top", (0, -12))).add_to(here)
        bounds.append((current.lat, current.lng))
        here.add_to(m)

    if preds and current is not None:
        fg = folium.FeatureGroup(name="Predicted next (top 3)")
        for i, p in enumerate(reversed(preds)):
            rank = len(preds) - i
            color = RANK_COLORS[rank - 1]
            west = p["lng"] < current.lng  # label on the side facing away from the user
            folium.PolyLine([(current.lat, current.lng), (p["lat"], p["lng"])], color=color, weight=6 - rank,
                            opacity=0.85, dash_array=None if rank == 1 else "8 8", line_cap="round").add_to(fg)
            folium.CircleMarker((p["lat"], p["lng"]), radius=11 - rank, color="#ffffff", weight=3, fill=True,
                                fill_color=color, fill_opacity=1,
                                tooltip=_label(f"{rank}. {p['name']} · {p['probability']:.0%}",
                                               "left" if west else "right", (-12, 0) if west else (12, 0)),
                                popup=folium.Popup(f"<b>{rank}. {p['name']}</b><br>{p['probability']:.1%} likely"
                                                   f"<br>{p['distance_km']} km away", max_width=240)).add_to(fg)
            bounds.append((p["lat"], p["lng"]))
        fg.add_to(m)

    Fullscreen(position="topleft", title="Full screen", title_cancel="Exit full screen").add_to(m)
    folium.LayerControl(collapsed=False, position="topright").add_to(m)
    extras = MacroElement()
    extras._template = Template(_CSS)
    m.get_root().add_child(extras)
    m.ns_center, m.ns_zoom = view_for(bounds or focus)
    m.location, m.zoom_start = list(m.ns_center), m.ns_zoom
    return m


def view_for(points: list[tuple[float, float]], width_px: int = 900, height_px: int = 480,
             min_zoom: int = 11, max_zoom: int = 15) -> tuple[tuple[float, float], int]:
    """Centre and zoom that fit all points, computed here instead of with Leaflet's fitBounds
    (which runs before the Streamlit iframe has its final size and frames the map badly)."""
    if not points:
        return BANGALORE, 12
    lats, lngs = [p[0] for p in points], [p[1] for p in points]
    center = ((min(lats) + max(lats)) / 2, (min(lngs) + max(lngs)) / 2)
    if len(points) == 1:
        return center, 14

    def merc(lat):
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

    lng_span = max(max(lngs) - min(lngs), 1e-6) / 360
    lat_span = max(merc(max(lats)) - merc(min(lats)), 1e-6) / (2 * math.pi)
    pad = 0.7  # leave room for labels
    z = min(math.log2(width_px * pad / 256 / lng_span), math.log2(height_px * pad / 256 / lat_span))
    return center, int(max(min_zoom, min(max_zoom, math.floor(z))))
