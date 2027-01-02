"""The readable training-data export: every CSV must stay under GitHub's 512 KB table limit."""
import shutil

import pandas as pd

from nextloc import export, simulate

ROOT = export.ROOT


def test_export_is_complete_and_viewable_on_github(tmp_path, monkeypatch):
    art = tmp_path / "artifacts"
    art.mkdir()
    for f in ("model.joblib", "metrics.json"):
        shutil.copy(ROOT / "artifacts" / f, art / f)
    monkeypatch.setattr(export, "OUT", tmp_path / "training")
    monkeypatch.setattr(export, "ARTIFACTS", art)
    monkeypatch.setattr(export, "MAX_BYTES", 60_000)  # small data, small limit: forces several files
    visits, people = simulate.generate(30, 21, 1)
    r = export.export(visits, people, days=21)

    files = sorted((tmp_path / "training" / "visits").glob("visits_*.csv"))
    assert len(files) == len(r["chunks"]) > 1
    parts = [pd.read_csv(f) for f in files]
    assert sum(map(len, parts)) == len(visits)                      # no visit lost
    users = [set(p.user_id) for p in parts]
    assert sum(map(len, users)) == visits.user_id.nunique()         # no user split across files
    assert all(f.stat().st_size < 512 * 1024 for f in (tmp_path / "training").rglob("*.csv"))
    assert parts[0].columns.tolist() == ["user_id", "location_id", "location", "arrival", "departure",
                                         "stay_minutes", "weekday"]
    ex = pd.read_csv(tmp_path / "training" / "miheer_training_examples.csv")
    assert set(ex.split) == {"train", "test"} and len(ex) == r["miheer_rows"]
    summary = (art / "model_summary.md").read_text()
    assert "45 destinations × 190 inputs" in summary and "Worked example" in summary


def test_feature_names_match_the_model():
    import joblib
    model = joblib.load(ROOT / "artifacts" / "model.joblib")
    assert len(export.feature_names()) == model.estimator.steps[-1][1].coef_.shape[1] == 190
