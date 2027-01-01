from mapview import build_map
from nextloc.locations import BY_NAME


def test_map_has_all_layers():
    home, work = BY_NAME["hsr layout"], BY_NAME["embassy tech village (orr)"]
    visits = [{"location_id": home.id, "arrival": "2026-11-01 08:00"},
              {"location_id": work.id, "arrival": "2026-11-01 09:00"},
              {"location_id": home.id, "arrival": "2026-11-01 19:00"}]
    preds = [{"name": "Koramangala 5th Block", "lat": 12.9345, "lng": 77.6190, "probability": 0.6, "distance_km": 7.8}]
    html = build_map(visits, work, {"gps": [12.934, 77.69], "accuracy": 35}, preds).get_root().render()
    for layer in ("Visited places (2)", "Recent trail", "You are here", "Predicted next (top 3)"):
        assert layer in html
    assert "1. Koramangala 5th Block · 60%" in html
    assert "Fullscreen" in html or "fullscreen" in html
    assert "GPS accuracy" in html


def test_google_tiles_layer_used_when_given():
    html = build_map([], google_tiles_url="https://tile.googleapis.com/v1/2dtiles/{z}/{x}/{y}?session=s&key=k") \
        .get_root().render()
    assert "Google Maps" in html and "tile.googleapis.com" in html


def test_map_without_history():
    html = build_map([]).get_root().render()
    assert "Visited places" not in html


def test_base_layer_priority():
    g = "https://tile.googleapis.com/v1/2dtiles/{z}/{x}/{y}?session=s&key=k"
    both = build_map([], google_tiles_url=g, carto_key="ck").get_root().render()
    assert "Google Maps" in both and "voyager" in both and "ck" in both
    carto_only = build_map([], carto_key="ck").get_root().render()
    assert "voyager" in carto_only and "Google Maps" not in carto_only
    none = build_map([]).get_root().render()
    assert "voyager" not in none and "World_Street_Map" in none


def test_most_visited_places_are_labelled_on_opposite_sides():
    from nextloc.locations import BY_NAME
    b, v = BY_NAME["bms college of engineering (bmsce)"].id, BY_NAME["vidyapeetha circle"].id
    g = BY_NAME["gandhi bazaar"].id
    visits = [{"location_id": b, "arrival": "2026-11-01 09:00"}] * 10 + \
             [{"location_id": v, "arrival": "2026-11-01 18:00"}] * 8 + [{"location_id": g, "arrival": "x"}] * 3
    html = build_map(visits).get_root().render()
    assert "★1 BMSCE · 10 visits" in html and "★2 Vidyapeetha Circle · 8 visits" in html
    # Vidyapeetha Circle lies west of BMSCE, so their labels point away from each other
    vi = html.index("★2 Vidyapeetha Circle")
    bi = html.index("★1 BMSCE")
    assert '"direction": "left"' in html[vi:vi + 300] and '"direction": "right"' in html[bi:bi + 300]
    # no duplicate label when the place is the user's current location
    here = build_map(visits, current=BY_NAME["vidyapeetha circle"]).get_root().render()
    assert "★2 Vidyapeetha Circle" not in here and "You · Vidyapeetha Circle" in here
