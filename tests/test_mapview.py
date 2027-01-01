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
