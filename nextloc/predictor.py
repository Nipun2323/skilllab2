"""Load the trained model and answer "where next?" for one user."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import joblib
import pandas as pd

from .features import Profile, context_row, transitions
from .locations import LOCATIONS, distance_km

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "artifacts" / "model.joblib"
METRICS_PATH = ROOT / "artifacts" / "metrics.json"


class Predictor:
    def __init__(self, model_path: Path = MODEL_PATH):
        if not model_path.exists():
            raise FileNotFoundError(f"{model_path} not found. Train first: python -m nextloc.train")
        self.model = joblib.load(model_path)
        self.metrics = json.loads(METRICS_PATH.read_text()) if METRICS_PATH.exists() else {}

    @property
    def model_name(self) -> str:
        return self.model.name

    def top_k(self, user_id: str, history: pd.DataFrame, cur_loc: int, prev_loc: int | None,
              when: dt.datetime, k: int = 3) -> list[dict]:
        """history: this user's visits (location_id, arrival, departure)."""
        profile = Profile()
        if len(history) > 1:
            h = history.assign(user_id=user_id)
            tr = transitions(h)
            if len(tr):
                profile.add(tr)
        row = context_row(user_id, cur_loc, prev_loc, when)
        probs = self.model.predict_proba(row, {user_id: profile})[0]
        here = LOCATIONS[cur_loc]
        out = []
        for i in probs.argsort()[::-1][:k]:
            loc = LOCATIONS[int(i)]
            out.append({
                "id": loc.id, "name": loc.name, "category": loc.category, "area": loc.area,
                "lat": loc.lat, "lng": loc.lng, "probability": float(probs[i]),
                "distance_km": round(distance_km(here, loc), 1),
                "visits_from_here": int(profile.T[cur_loc, loc.id]),
            })
        return out
