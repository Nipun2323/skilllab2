# NextStop Bangalore: next-location prediction

A web app that predicts a user's **top 3 most likely next locations in Bangalore**, using a model
trained on movement histories. You can type your current location or share your live (GPS)
location. It has sign-in, a sample admin account and a sample user, **Miheer**, with 90 days of history.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m webapp.app          # seeds the database on first run
```

Open http://localhost:5000 (use `localhost`: browsers only allow live location on HTTPS or localhost).

| Role  | Username | Password     |
|-------|----------|--------------|
| Admin | `admin`  | `Admin@123`  |
| User  | `miheer` | `Miheer@123` |

These are demo credentials. Change them before putting the app anywhere public.

## Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io → **Create app** → **Deploy a public app from GitHub**.
2. Repository: `Nipun2323/skilllab2` · Branch: `main` · **Main file path: `streamlit_app.py`**
3. Under **Advanced settings**, choose Python **3.12** (3.11–3.13 also work), then click **Deploy**.

Streamlit installs `requirements.txt` automatically. The first start takes a few minutes.

If the form says **"This file does not exist"**, the Repository or Branch field is pointing somewhere else. Instead, click
**"Paste GitHub URL"** and paste `https://github.com/Nipun2323/skilllab2/blob/main/streamlit_app.py`.

Run the Streamlit version locally with `streamlit run streamlit_app.py`.

### Live map (Streamlit)
The Predict page has an interactive map with layers you can switch on and off: **visited places** (sized by visit
count), **recent trail** (your last 8 visits in order), **you are here** (the snapped place, plus your raw GPS point and
its accuracy circle), and the **top-3 predictions** with probabilities. The history pages show the visited-places map.
Live location refreshes when you click "Refresh my location". It doesn't track you continuously.

On Streamlit Cloud, the SQLite database resets whenever the app restarts or goes to sleep. The admin account and
Miheer's data are re-created automatically, but accounts and check-ins added later are lost. For persistent
accounts you'd need an external database.

To retrain (about 2 minutes): `python -m nextloc.train`, then `python -m webapp.seed --reset`.
Run the tests with `pytest -q`.

## What it does

- **Sign in / sign up.** Passwords are hashed (Werkzeug PBKDF2), sessions are cookie-based, and every POST is CSRF-protected.
  Admins get an admin panel; normal users don't.
- **Two ways to give your location.**
  1. *Enter location*: an autocomplete list of 42 Bangalore places.
  2. *Use live location*: the browser asks permission, then the GPS fix is snapped to the nearest known place.
     Fixes outside Bangalore, or more than 3 km from any known place, are rejected with a clear message.
- **Top-3 prediction**, with probability, distance, how often *you* made that trip, and a map (Leaflet + OpenStreetMap).
  You can predict for "now" (IST) or any day and time.
- **Check in** saves a visit to your history, so new users' predictions become personal over time.
- **Admin panel**: all accounts, visit counts, the model comparison table, and each user's history, with predictions made on their behalf.

## The model

### Data (read this first)
There is **no public, verifiable dataset of individual movement traces for Bangalore**, so the training data is
**simulated** (`nextloc/simulate.py`): 300 people × 90 days, 74k visits, 42 real Bangalore places at approximate coordinates.
Each simulated person has a persona (IT professional, student or business), a home, a workplace or college chosen by
distance (gravity model), favourite spots, weekly habits (for example gym on Mon/Wed/Fri), weekend style, and random
exploration (3–12% of trips). Miheer is user #1, with a fixed routine: lives in HSR Layout, works at Embassy Tech Village
on the ORR, goes to Koramangala 5th Block on Tue/Thu evenings, and Cubbon Park on Sunday mornings.

**The accuracy numbers below measure how well each model recovers those simulated routines. They are not accuracy
on real people.** Real data would score lower. To use real data, replace the CSV with rows of
`user_id, location_id, arrival, departure` and rerun training. Nothing else changes.

### Features
Each training example is "user is at *A*, came from *B*, leaving at time *t*: where next?"
- Context: current place, previous place, hour (sin/cos), day of week, weekend flag, time-of-day slot.
- Personal history: the user's own transition frequencies from the current place, overall, in the same time slot
  and on the same weekday, plus their overall place frequencies. On training rows these are computed
  *leave-one-out*, so a row never sees its own answer.
- For 10% of training rows the personal features are blanked, so the model also works for brand-new users.

### Results (temporal split: first 72 days train, last 18 days test)

| Model | Top-1 | **Top-3** | MRR |
|---|---|---|---|
| Global popularity (baseline) | 4.5% | 13.5% | 0.156 |
| Markov chain, global 1st order | 11.0% | 27.1% | 0.259 |
| Personal Markov, 1st order | 55.9% | 76.5% | 0.684 |
| Personal Markov + time context | 61.3% | 80.0% | 0.725 |
| **Logistic regression (selected)** | **70.2%** | **83.3%** | **0.785** |
| Random forest | 66.4% | 79.2% | 0.748 |
| Gradient boosting (HistGB) | 64.7% | 81.6% | 0.752 |

The model with the best top-3 accuracy is refit on all data and saved to `artifacts/model.joblib`.
The admin panel shows the live numbers from `artifacts/metrics.json`.

Why logistic regression beats the tree models: the personal-history features line up one-to-one with the classes
("P(user goes to place k)" → class k). A linear model uses that alignment directly, while trees have to learn it with
many splits across 42 classes.

### Limitations
- Simulated data (see above). Miheer's own test set is only ~56 trips, so his per-user score moves a few points between runs.
- Predictions cover 42 places only. Anywhere else is snapped to the nearest of them, or rejected if it's more than 3 km away.
- Live location needs HTTPS or `localhost` (a browser rule). On a LAN IP over plain HTTP, use "Enter location".
- The map needs internet access to load Leaflet and the OpenStreetMap tiles. Predictions work without it.

## Project layout
```
nextloc/      locations.py (places), simulate.py (data), features.py, models.py, train.py, predictor.py, service.py
streamlit_app.py   Streamlit version of the app (same model, accounts and data)
mapview.py         interactive map (folium/Leaflet) used by the Streamlit app
webapp/       app.py (Flask routes), db.py (SQLite), seed.py (admin + Miheer), templates/, static/
artifacts/    model.joblib, metrics.json
data/         miheer_sample_visits.csv (the full simulated CSV is regenerated by training)
tests/        pytest suite
```
