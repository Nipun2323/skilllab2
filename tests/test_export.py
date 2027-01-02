"""The readable training-data export: every CSV must stay under GitHub's 512 KB table limit."""
import shutil

import pandas as pd

from nextloc import export, simulate

ROOT = export.ROOT


def test_export_sample_is_viewable_on_github(tmp_path, monkeypatch):
    art = tmp_path / "artifacts"
    art.mkdir()
    for f in ("model.joblib", "metrics.json"):
        shutil.copy(ROOT / "artifacts" / f, art / f)
    monkeypatch.setattr(export, "OUT", tmp_path / "training")
    monkeypatch.setattr(export, "ARTIFACTS", art)
    visits, people = simulate.generate(12, 60, 1)
    r = export.export(visits, people, days=60)

    out = tmp_path / "training"
    v = pd.read_csv(out / "visits.csv")
    assert len(v) == r["sample_visits"] == 981 and v.user_id.nunique() == 10
    assert set(v.user_id) == set(export.SAMPLE_USERS)
    # the sample is the earliest visits, with nothing skipped inside its time window
    full = visits[visits.user_id.isin(export.SAMPLE_USERS)]
    assert (pd.to_datetime(full.arrival) < pd.to_datetime(v.arrival).max()).sum() <= 981
    assert len(pd.read_csv(out / "people.csv")) == 10
    assert all(f.stat().st_size < 512 * 1024 for f in out.rglob("*.csv"))
    assert v.columns.tolist() == ["user_id", "location_id", "location", "arrival", "departure",
                                  "stay_minutes", "weekday"]
    readme = (out / "README.md").read_text()
    assert "981 visits by 10 people" in readme and f"{len(visits):,} visits by 12 people" in readme
    summary = (art / "model_summary.md").read_text()
    assert "45 destinations × 190 inputs" in summary and "Worked example" in summary


def test_feature_names_match_the_model():
    import joblib
    model = joblib.load(ROOT / "artifacts" / "model.joblib")
    assert len(export.feature_names()) == model.estimator.steps[-1][1].coef_.shape[1] == 190
