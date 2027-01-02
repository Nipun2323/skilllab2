"""Write the training data and a summary of the trained model in forms GitHub can display.

GitHub shows a .csv as a table only up to 512 KB, and shows model.joblib (a binary file) as raw bytes.
This writes, from the data the model was trained on:

  data/training/locations.csv           the 45 Bangalore places (id -> name, area, coordinates)
  data/training/people.csv              the 300 simulated people and their routines
  data/training/visits/visits_NN.csv    all visits, split by user into files under 480 KB
  data/training/miheer_training_examples.csv   Miheer's rows as the model sees them (from, time, next)
  data/training/README.md               what each file and column means
  artifacts/model_summary.md            what is inside model.joblib, in plain language

Usage:  python -m nextloc.export          (train.py also calls it after training)
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import simulate
from .features import add_time_columns, build_features, build_profiles, transitions
from .locations import LOCATIONS, N_LOCATIONS

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "training"
ARTIFACTS = ROOT / "artifacts"
MAX_BYTES = 480_000  # GitHub renders CSV tables up to 512 KB
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLOTS = ["night (22-06)", "morning (06-12)", "afternoon (12-17)", "evening (17-22)"]
NAME = {loc.id: loc.name for loc in LOCATIONS}


def feature_names() -> list[str]:
    """Names of the 190 model inputs, in the order build_features produces them."""
    ctx = ["current place id", "previous place id", "hour (sin)", "hour (cos)", "weekday", "is weekend",
           "time slot", "log trips from here", "log trips from here in this slot", "log trips from here on this weekday"]
    groups = [("share of trips from here to", ""), ("share of trips from here in this slot to", ""),
              ("share of trips from here on this weekday to", ""), ("share of all trips to", "")]
    return ctx + [f"{g} {NAME[i]}" for g, _ in groups for i in range(N_LOCATIONS)]


def _minute(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.strftime("%Y-%m-%d %H:%M")


def _write_chunks(visits: pd.DataFrame) -> list[dict]:
    """Split visits by user (never splitting one user) so each file stays under MAX_BYTES."""
    vdir = OUT / "visits"
    vdir.mkdir(parents=True, exist_ok=True)
    for old in vdir.glob("visits_*.csv"):
        old.unlink()
    files, batch, size = [], [], 0
    header = ",".join(visits.columns) + "\n"

    def flush():
        df = pd.concat(batch)
        name = f"visits_{len(files) + 1:02d}.csv"
        df.to_csv(vdir / name, index=False)
        files.append({"file": name, "users": f"{df.user_id.iloc[0]} … {df.user_id.iloc[-1]}",
                      "n_users": df.user_id.nunique(), "rows": len(df),
                      "kb": round((vdir / name).stat().st_size / 1024)})

    for _, g in visits.groupby("user_id", sort=False):
        s = len(g.to_csv(index=False)) - len(header)
        if batch and size + s > MAX_BYTES:
            flush()
            batch, size = [], 0
        batch.append(g)
        size += s
    if batch:
        flush()
    return files


def export(visits: pd.DataFrame | None = None, people: list | None = None, days: int = 90) -> dict:
    if visits is None:
        visits = pd.read_csv(DATA / "bangalore_visits.csv")
    if people is None:
        people = json.loads((DATA / "people.json").read_text())
    people = [p if isinstance(p, dict) else {**p.__dict__, "evening_days": sorted(p.evening_days)} for p in people]
    OUT.mkdir(parents=True, exist_ok=True)

    # 1. places
    pd.DataFrame([{"location_id": l.id, "name": l.name, "category": l.category, "area": l.area,
                   "lat": l.lat, "lng": l.lng} for l in LOCATIONS]).to_csv(OUT / "locations.csv", index=False)

    # 2. people and their routines
    names = lambda ids: "; ".join(NAME[int(i)] for i in ids)  # noqa: E731
    pd.DataFrame([{
        "user_id": p["user_id"], "name": p["name"], "persona": p["persona"],
        "home": NAME[p["home"]], "work_or_college": NAME[p["anchor"]],
        "favourite_food_spots": names(p["food"]), "leisure": names(p["leisure"]), "malls": names(p["malls"]),
        "regular_evening_out": ", ".join(DAYS[d] for d in p["evening_days"]),
        "evening_place": NAME[p["evening_place"]], "lunch_out_prob": round(p["lunch_out_p"], 2),
        "explore_prob": round(p["explore_p"], 2), "weekend_style": p["weekend_style"],
    } for p in people]).to_csv(OUT / "people.csv", index=False)

    # 3. every visit, readable
    v = visits.sort_values(["user_id", "arrival"]).reset_index(drop=True)
    arr, dep = pd.to_datetime(v.arrival), pd.to_datetime(v.departure)
    readable = pd.DataFrame({
        "user_id": v.user_id, "location_id": v.location_id, "location": v.location_id.map(NAME),
        "arrival": _minute(v.arrival), "departure": _minute(v.departure),
        "stay_minutes": ((dep - arr).dt.total_seconds() // 60).astype(int),
        "weekday": arr.dt.day_of_week.map(dict(enumerate(DAYS))),
    })
    chunks = _write_chunks(readable)

    # 4. Miheer's training examples: exactly what the model learns from
    tr = transitions(visits)
    cutoff = simulate.START_DATE + dt.timedelta(days=int(days * 0.8))
    m = tr[tr.user_id == "miheer"]
    pd.DataFrame({
        "left_at": _minute(m.dep_time), "weekday": m.dow.map(dict(enumerate(DAYS))),
        "time_slot": m.bucket.map(dict(enumerate(SLOTS))),
        "from (current place)": m.cur_loc.map(NAME),
        "came from (previous place)": m.prev_loc.map(lambda i: NAME.get(int(i), "(start)")),
        "went to next (label)": m.next_loc.map(NAME),
        "split": np.where(m.dep_time.dt.date < cutoff, "train", "test"),
    }).to_csv(OUT / "miheer_training_examples.csv", index=False)

    counts = {"visits": len(visits), "users": int(visits.user_id.nunique()), "transitions": len(tr),
              "train": int((tr.dep_time.dt.date < cutoff).sum()), "test": int((tr.dep_time.dt.date >= cutoff).sum()),
              "first_day": str(simulate.START_DATE), "test_from": str(cutoff), "miheer_rows": len(m)}
    _write_readme(chunks, counts)
    _write_model_summary(tr)
    return {"chunks": chunks, **counts}


def _write_readme(chunks: list[dict], c: dict) -> None:
    rows = "\n".join(f"| [`visits/{f['file']}`](visits/{f['file']}) | {f['users']} | {f['n_users']} | "
                     f"{f['rows']:,} | {f['kb']} KB |" for f in chunks)
    (OUT / "README.md").write_text(f"""# Training data

The model was trained on **{c['visits']:,} visits** by **{c['users']} people** over 90 days in Bangalore
({c['first_day']} onwards). Each visit is one stay at one place, with arrival and departure times.

> **This data is simulated.** No public dataset of real people's movements in Bangalore exists, so
> `nextloc/simulate.py` generates realistic routines (home, work or college, lunch, evening outings,
> weekends). Accuracy figures measure how well the model learns these routines, not real behaviour.

Click any file below: GitHub shows it as a searchable table.

## Files

| File | What it is |
|---|---|
| [`locations.csv`](locations.csv) | The 45 places the model knows: id, name, category, area, latitude, longitude |
| [`people.csv`](people.csv) | The 300 simulated people: home, work or college, favourite spots, habits |
| [`miheer_training_examples.csv`](miheer_training_examples.csv) | Miheer's {c['miheer_rows']} trips exactly as the model learns them (from → next), with the train/test split |
| `visits/visits_NN.csv` | Every visit, split by user into files GitHub can display (below) |

### All visits

| File | Users | People | Rows | Size |
|---|---|---|---|---|
{rows}

Columns: `user_id`, `location_id` (see `locations.csv`), `location`, `arrival`, `departure`,
`stay_minutes`, `weekday`.

## How the visits become training examples

A **transition** is one trip: "the person was at *A* (having come from *P*), left at time *t*, and went
to *B*". The model learns to predict *B* from *A*, *P*, *t* and the person's own history.

* {c['visits']:,} visits → **{c['transitions']:,} transitions** (a trip needs a next visit; staying put is not a trip)
* **Temporal split:** trips before **{c['test_from']}** train the model ({c['train']:,}); trips on or after it
  test it ({c['test']:,}). The model is always judged on days it has never seen.

Regenerate everything with `python -m nextloc.train` (the same seed gives identical data).
""")


def _write_model_summary(tr: pd.DataFrame) -> None:
    model = joblib.load(ARTIFACTS / "model.joblib")
    metrics = json.loads((ARTIFACTS / "metrics.json").read_text())
    pipe = model.estimator
    scaler, lr = pipe.steps[0][1], pipe.steps[-1][1]
    W = lr.coef_  # (classes, features), on standardised inputs
    fn = feature_names()
    groups = [("Context (place, previous place, time)", slice(0, 10)),
              ("Your trips from here to each place", slice(10, 10 + N_LOCATIONS)),
              ("Your trips from here in this time slot", slice(10 + N_LOCATIONS, 10 + 2 * N_LOCATIONS)),
              ("Your trips from here on this weekday", slice(10 + 2 * N_LOCATIONS, 10 + 3 * N_LOCATIONS)),
              ("Your overall favourite places", slice(10 + 3 * N_LOCATIONS, 10 + 4 * N_LOCATIONS))]
    imp = np.abs(W).sum(axis=0)
    share = {g: imp[s].sum() / imp.sum() for g, s in groups}
    top = "\n".join(f"| {i + 1} | {fn[j]} | {imp[j] / imp.sum():.1%} |" for i, j in enumerate(imp.argsort()[::-1][:10]))
    res = "\n".join(f"| {r['name']}{' ✅' if r['name'] == metrics['selected'] else ''} | {r['top1']:.1%} | "
                    f"{r['top3']:.1%} | {r['mrr']:.3f} |" for r in sorted(metrics["results"], key=lambda r: -r["top3"]))

    # A worked example: Miheer at home (Vidyapeetha Circle) on a Monday at 08:15
    profiles = build_profiles(tr)
    home = next(l.id for l in LOCATIONS if l.name == "Vidyapeetha Circle")
    row = pd.DataFrame([{"user_id": "miheer", "cur_loc": home, "prev_loc": N_LOCATIONS,
                         "dep_time": pd.Timestamp("2026-11-30 08:15")}])
    row = add_time_columns(row)
    x = build_features(row, profiles)
    p = model.predict_proba(row, profiles)[0]
    best = p.argsort()[::-1][:3]
    z = scaler.transform(x)[0]
    contrib = W[list(lr.classes_).index(best[0])] * z
    def shown(j):  # place-id inputs are easier to read as names
        if j in (0, 1):
            return NAME.get(int(x[0, j]), "(none)")
        return f"{x[0, j]:.2f}"
    why = "\n".join(f"| {fn[j]} | {shown(j)} | {contrib[j]:+.2f} |" for j in contrib.argsort()[::-1][:5])
    ex = "\n".join(f"| {k + 1} | {NAME[int(i)]} | {p[i]:.0%} |" for k, i in enumerate(best))

    (ARTIFACTS / "model_summary.md").write_text(f"""# What is inside `model.joblib`

`model.joblib` is the trained model saved in Python's binary format (joblib), so GitHub cannot show it as
text. The app loads it with `joblib.load`. This page describes what it contains.

**Selected model:** {metrics['selected']}, chosen because it had the best top-3 accuracy of the
{len(metrics['results'])} models compared. Trained {metrics['trained_at'][:10]} on {metrics['data']['transitions']:,} trips
by {metrics['data']['users']} simulated people (see [`data/training/`](../data/training/README.md)).

## Structure

```
SklearnModel                     (nextloc/models.py: turns a user's history into features, then asks the pipeline)
└── Pipeline
    ├── StandardScaler           190 means + 190 spreads, so every input is on the same scale
    └── LogisticRegression       {W.shape[0]} destinations × {W.shape[1]} inputs = {W.size:,} weights + {W.shape[0]} intercepts
```

For a prediction, each destination gets a score = intercept + Σ (weight × scaled input). Softmax turns the
{W.shape[0]} scores into probabilities that add up to 100%, and the app shows the top 3.

## The 190 inputs

| Group | Inputs | Share of the model's total weight |
|---|---|---|
""" + "\n".join(f"| {g} | {s.stop - s.start} | {share[g]:.1%} |" for g, s in groups) + f"""

"Share of trips" means: of the times this person left their current place, the fraction that went to each
destination (computed from their own history, separately overall, for the time slot, and for the weekday).
Time slots: {', '.join(SLOTS)}.

### The 10 most influential inputs

| # | Input | Share of total weight |
|---|---|---|
{top}

Individually, the time inputs weigh most because they matter for every destination. As groups, the four
kinds of personal habit carry {1 - share[groups[0][0]]:.0%} of the weight: the model mostly learns **how much to
trust each kind of habit**, and uses the time to choose between them.

## Worked example

Miheer is at home (Vidyapeetha Circle) on a Monday at 08:15. The model says:

| Rank | Place | Probability |
|---|---|---|
{ex}

Inputs that pushed **{NAME[int(best[0])]}** up the most:

| Input | Value | Effect on score |
|---|---|---|
{why}

## How it scored (test days never seen in training)

| Model | Top-1 | Top-3 | MRR |
|---|---|---|---|
{res}

Top-3 = the real next place was among the 3 shown. MRR = average of 1/rank of the real next place.
Full numbers: [`metrics.json`](metrics.json).
""")


if __name__ == "__main__":
    r = export()
    print(f"Wrote {len(r['chunks'])} visit files, people, locations, Miheer examples, README and model summary")
    for f in r["chunks"]:
        print(f"  {f['file']}: {f['n_users']} users, {f['rows']} rows, {f['kb']} KB")
