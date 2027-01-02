"""Train and compare next-location models on simulated Bangalore traces.

Usage:  python -m nextloc.train [--users 300] [--days 90] [--fast]

Protocol
  * Temporal split per user: first 80% of days train, last 20% test
    (we predict the future from the past, never the other way round).
  * Personal profiles for test rows are built from training data only.
  * Metrics: top-1 accuracy, top-3 accuracy (the app shows 3 places), MRR.
  * The model with the best top-3 accuracy is refit on all data and saved.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import simulate
from .features import CATEGORICAL_COLUMNS, build_profiles, transitions
from .locations import LOCATIONS
from .models import GlobalMarkov, PersonalMarkov, Popularity, SklearnModel

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ARTIFACTS = ROOT / "artifacts"


def evaluate(probs: np.ndarray, y: np.ndarray) -> dict:
    order = np.argsort(-probs, axis=1)
    rank = np.argmax(order == y[:, None], axis=1) + 1
    return {
        "top1": float(np.mean(rank == 1)),
        "top3": float(np.mean(rank <= 3)),
        "mrr": float(np.mean(1.0 / rank)),
        "n": int(len(y)),
    }


def candidates(fast: bool):
    # Regularised settings: the default lr=0.1 / 31 leaves overfits the 42-class problem.
    hgb = HistGradientBoostingClassifier(
        max_iter=80 if fast else 300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=50,
        l2_regularization=1.0, categorical_features=CATEGORICAL_COLUMNS, early_stopping=False,
        random_state=0)
    rf = RandomForestClassifier(n_estimators=60 if fast else 150, max_depth=18, min_samples_leaf=3,
                                n_jobs=-1, random_state=0)
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=300 if fast else 800))
    return [
        Popularity(),
        GlobalMarkov(),
        PersonalMarkov(use_time=False),
        PersonalMarkov(use_time=True),
        SklearnModel("Logistic regression (multinomial)", lr),
        SklearnModel("Random forest", rf),
        SklearnModel("Gradient boosting (HistGradientBoosting)", hgb),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=300)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fast", action="store_true", help="smaller models, for quick checks")
    args = ap.parse_args()
    run(args.users, args.days, args.seed, args.fast)


def run(users: int = 300, days: int = 90, seed: int = 42, fast: bool = False) -> dict:
    args = argparse.Namespace(users=users, days=days, seed=seed, fast=fast)
    DATA_DIR.mkdir(exist_ok=True)
    ARTIFACTS.mkdir(exist_ok=True)

    print(f"Simulating {args.users} users x {args.days} days in Bangalore ...")
    visits, people = simulate.generate(args.users, args.days, args.seed)
    visits.to_csv(DATA_DIR / "bangalore_visits.csv", index=False)
    visits[visits["user_id"] == "miheer"].to_csv(DATA_DIR / "miheer_sample_visits.csv", index=False)
    with open(DATA_DIR / "people.json", "w") as f:
        json.dump([{**p.__dict__, "evening_days": sorted(p.evening_days)} for p in people], f, indent=1)

    tr = transitions(visits)
    cutoff = simulate.START_DATE + dt.timedelta(days=int(args.days * 0.8))
    is_train = tr["dep_time"].dt.date < cutoff
    train, test = tr[is_train].reset_index(drop=True), tr[~is_train].reset_index(drop=True)
    print(f"{len(visits)} visits -> {len(tr)} transitions (train {len(train)}, test {len(test)}), "
          f"{len(LOCATIONS)} locations")

    train_profiles = build_profiles(train)
    y = test["next_loc"].to_numpy()
    is_miheer = (test["user_id"] == "miheer").to_numpy()
    results = []
    for model in candidates(args.fast):
        t0 = time.time()
        model.fit(train, train_profiles)
        fit_s = time.time() - t0
        probs = model.predict_proba(test, train_profiles)
        m = evaluate(probs, y)
        m["miheer_top3"] = evaluate(probs[is_miheer], y[is_miheer])["top3"] if is_miheer.any() else None
        m.update(name=model.name, fit_seconds=round(fit_s, 1))
        results.append((model, m))
        print(f"  {model.name:45s} top1={m['top1']:.3f} top3={m['top3']:.3f} mrr={m['mrr']:.3f} "
              f"miheer_top3={m['miheer_top3']:.3f} ({fit_s:.1f}s)")

    best_model, best = max(results, key=lambda r: (r[1]["top3"], r[1]["mrr"]))
    print(f"Best by top-3 accuracy: {best['name']}. Refitting on all data ...")
    all_profiles = build_profiles(tr)
    final = [m for m in candidates(args.fast) if m.name == best_model.name][0]
    final.fit(tr, all_profiles)

    joblib.dump(final, ARTIFACTS / "model.joblib", compress=3)
    report = {
        "trained_at": dt.datetime.now().isoformat(timespec="seconds"),
        "city": "Bangalore",
        "data": {"users": args.users, "days": args.days, "visits": int(len(visits)),
                 "transitions": int(len(tr)), "train": int(len(train)), "test": int(len(test)),
                 "locations": len(LOCATIONS), "split": f"temporal, test = days on/after {cutoff}",
                 "source": "simulated (see nextloc/simulate.py)"},
        "selected": best["name"],
        "results": [m for _, m in results],
    }
    with open(ARTIFACTS / "metrics.json", "w") as f:
        json.dump(report, f, indent=2)
    print(f"Saved {ARTIFACTS / 'model.joblib'} and metrics.json")
    from . import export  # readable copies for GitHub: data/training/ and artifacts/model_summary.md
    export.export(visits, people, args.days)
    print("Wrote data/training/ and artifacts/model_summary.md")
    return report


if __name__ == "__main__":
    main()
