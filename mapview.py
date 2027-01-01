"""Interactive Leaflet map (via folium) for the Streamlit app.

Layers (toggle them with the control in the top-right corner):
  * Visited places: every place in the user's history, sized by visit count
  * Recent trail: the user's last visits in order
  * You are here: the current place, plus the raw GPS fix and its accuracy circle
  * Predicted next: the top-3 predictions, numbered and linked to the current place
"""
from __future__ import annotations

import math
from collections import Counter

import folium
from branca.element import MacroElement, Template  # noqa: F401  (legend)

from nextloc.locations import LOCATIONS

BANGALORE = (12.9716, 77.5946)
RANK_COLORS = ["#0f766e", "#2e90fa", "#f59e0b"]
VISITED_COLOR = "#7c3aed"

_LEGEND = """
{% macro html(this, kwargs) %}
<div style="position:absolute; bottom:24px; left:12px; z-index:9999; background:#fff; padding:8px 12px;
            border-radius:8px; box-shadow:0 1px 4px rgba(0,0,0,.3); font:13px/1.6 system-ui,sans-serif;">
  <div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#1b1f24"></span> You are here</div>
  <div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#0f766e"></span>
       <span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#2e90fa"></span>
       <span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#f59e0b"></span> Predicted 1 / 2 / 3</div>
  <div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#7c3aed;opacity:.6"></span> Visited (size = visits)</div>
</div>
{% endmacro %}
"""


def build_map(visits: list[dict], current=None, info: dict | None = None,
              preds: list[dict] | None = None, trail_len: int = 8) -> folium.Map:
    """visits: [{'location_id', 'arrival'}] oldest first. current: a Location or None."""
    m = folium.Map(location=BANGALORE, zoom_start=11, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="Street map").add_to(m)
    bounds: list[tuple[float, float]] = []

    # Visited places
    if visits:
        counts = Counter(v["location_id"] for v in visits)
        last_seen = {v["location_id"]: v["arrival"] for v in visits}
        top = max(counts.values())
        visited = folium.FeatureGroup(name=f"Visited places ({len(counts)})")
        for lid, c in counts.most_common():
            loc = LOCATIONS[lid]
            folium.CircleMarker(
                (loc.lat, loc.lng), radius=5 + 13 * math.sqrt(c / top), color=VISITED_COLOR, weight=1,
                fill=True, fill_color=VISITED_COLOR, fill_opacity=0.45,
                tooltip=f"{loc.name}: {c} visit{'s' if c != 1 else ''}",
                popup=folium.Popup(f"<b>{loc.name}</b><br>{c} visits<br>last: {str(last_seen[lid])[:16]}",
                                   max_width=220),
            ).add_to(visited)
            bounds.append((loc.lat, loc.lng))
        visited.add_to(m)

        trail = [LOCATIONS[v["location_id"]] for v in visits[-trail_len:]]
        if len(trail) > 1:
            fg = folium.FeatureGroup(name=f"Recent trail (last {len(trail)} visits)", show=current is None)
            folium.PolyLine([(l.lat, l.lng) for l in trail], color=VISITED_COLOR, weight=2, opacity=0.7,
                            dash_array="4 6", tooltip="Recent trail").add_to(fg)
            for i, l in enumerate(trail, 1):
                folium.CircleMarker((l.lat, l.lng), radius=4, color=VISITED_COLOR, weight=2, fill=True,
                                    fill_color="#ffffff", fill_opacity=1,
                                    tooltip=f"Trail stop {i} of {len(trail)}: {l.name}").add_to(fg)
            fg.add_to(m)

    # Current position
    if current is not None:
        here = folium.FeatureGroup(name="You are here")
        folium.CircleMarker((current.lat, current.lng), radius=11, color="#ffffff", weight=3, fill=True,
                            fill_color="#1b1f24", fill_opacity=1,
                            tooltip=folium.Tooltip(f"You: {current.name}", permanent=True, direction="top",
                                                   offset=(0, -12))).add_to(here)
        bounds.append((current.lat, current.lng))
        gps = (info or {}).get("gps")
        if gps:
            folium.CircleMarker(gps, radius=6, color="#b42318", fill=True, fill_opacity=1,
                                tooltip="Your GPS position").add_to(here)
            if (info or {}).get("accuracy"):
                folium.Circle(gps, radius=float(info["accuracy"]), color="#b42318", weight=1, fill=True,
                              fill_opacity=0.08, tooltip=f"GPS accuracy ±{round(info['accuracy'])} m").add_to(here)
            bounds.append(tuple(gps))
        here.add_to(m)

    # Predictions
    if preds and current is not None:
        fg = folium.FeatureGroup(name="Predicted next (top 3)")
        for i, p in enumerate(reversed(preds)):
            rank = len(preds) - i
            color = RANK_COLORS[rank - 1]
            west = p["lng"] < current.lng  # put the label on the side facing away from the user
            folium.PolyLine([(current.lat, current.lng), (p["lat"], p["lng"])], color=color,
                            weight=6 - rank, opacity=0.9, dash_array=None if rank == 1 else "8 8").add_to(fg)
            folium.CircleMarker((p["lat"], p["lng"]), radius=11 - rank, color="#ffffff", weight=3, fill=True,
                                fill_color=color, fill_opacity=1,
                                tooltip=folium.Tooltip(f"{rank}. {p['name']} ({p['probability']:.0%})",
                                                       permanent=True, direction="left" if west else "right",
                                                       offset=(-10, 0) if west else (10, 0)),
                                popup=folium.Popup(f"<b>{rank}. {p['name']}</b><br>{p['probability']:.1%} likely"
                                                   f"<br>{p['distance_km']} km away", max_width=220)).add_to(fg)
            bounds.append((p["lat"], p["lng"]))
        fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    legend = MacroElement()
    legend._template = Template(_LEGEND)
    m.get_root().add_child(legend)
    if len(bounds) > 1:
        m.fit_bounds(bounds, padding=(30, 30), max_zoom=14)
    elif bounds:
        m.location, m.zoom_start = bounds[0], 13
    return m
