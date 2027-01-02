# Syncromove: next-location prediction

A web app that predicts a user's **top 3 most likely next locations in Bangalore**, using a model
trained on movement histories. You can type your current location or share your live (GPS)
location. It has sign-in, a sample admin account and a sample user, **Miheer**, with 90 days of history.
Miheer is a BMSCE student who lives near Vidyapeetha Circle; his two most visited places are BMSCE (106 visits)
and Vidyapeetha Circle (87).

**Read more:**
* [Low-level design](docs/LOW_LEVEL_DESIGN.md): modules, classes, database tables, and the training and prediction flows, with diagrams
* [Training data](data/training/README.md): all 73,868 visits the model learned from, as tables you can browse on GitHub
* [What is inside the model](artifacts/model_summary.md): `model.joblib` explained in plain language, with a worked example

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

### Look and feel

Dark "night city" theme (`ui_style.py`): original skyline artwork with an animated route, open stat strips and a
ranked 01/02/03 prediction list instead of boxed cards, a route line of your most visited places, hover glows,
pop-in animations, toast notifications after each prediction and a **Why these places?** pop-up that explains the
top 3 from your own history.

### Live database: Supabase

Every check-in and every location a user enters (typed or live GPS, with the top-3 result) is written to
Supabase within a second, and on restart the app reloads accounts and visits from it, so nothing is lost when
Streamlit Cloud resets its disk.

1. **Tables:** `supabase/migrations/20270102000000_syncromove_live_locations.sql` creates `sm_users`, `sm_visits`,
   `sm_location_events` and the view `sm_live_locations`. With the Supabase GitHub integration (working directory
   `.`, *Deploy to production* on, production branch `main`) it is applied automatically when it reaches `main`.
   Without the integration, paste the file into **SQL Editor** and run it.
2. **Secrets** (Streamlit Cloud → app → Settings → Secrets):
   ```toml
   SUPABASE_URL = "https://<project-ref>.supabase.co"
   SUPABASE_SECRET_KEY = "sb_secret_..."   # Supabase → Project Settings → API Keys → Secret keys
   ```
3. **Watch it live:** Supabase → **Table Editor** → `sm_location_events` (or `sm_live_locations`, newest first).
4. **Per user:** `supabase/migrations/20270102010000_syncromove_per_user_views.sql` gives every account its own pair,
   created automatically by a trigger when the account reaches `sm_users` (the app copies all accounts, including
   `admin` and `miheer`, at startup): `sm_user_<username>_visits` and `sm_user_<username>_locations`, e.g.
   `sm_user_miheer_visits`. They are views over the shared tables, so they open like tables in Table Editor but
   the app still writes to one place, and new sign-ups need no schema change.

Security: Row Level Security is on with no policies, and the public key has no privileges, so the tables can't be
read from a browser; only the server's secret key can read and write, and it cannot delete. Live-GPS rows include
the raw browser coordinates and accuracy, so treat this database as personal data. Never commit the secret key.

### Optional secrets: GitHub saving and Google Maps

In Streamlit Cloud, open your app → **Settings → Secrets** and paste (see `.streamlit/secrets.toml.example`):

```toml
GITHUB_TOKEN = "github_pat_..."        # saves check-ins and location events to GitHub
GOOGLE_MAPS_API_KEY = "AIza..."        # Google Maps as the base map
CARTO_API_KEY = "..."                  # or: free Google-like "Voyager" map by CARTO
```

**GitHub saving (`GITHUB_TOKEN`).** Create a *fine-grained personal access token* on GitHub (Settings → Developer
settings → Fine-grained tokens) with access to **only this repository** and the permission **Contents: Read and
write**. With it, every check-in and every location entered for a prediction (typed or live) is appended within
seconds to CSV files on the **`live-data` branch**, in `data/live/`:

- `visits.csv`: check-ins (user, place, the place's coordinates, time, typed or live GPS)
- `location_events.csv`: every location entered for a prediction, with the top-3 result
- `users.csv`: accounts, **only if the repo is private** (it contains password hashes)

When the app restarts (Streamlit Cloud resets its disk), it reloads these files, so history survives.
It writes to `live-data`, not `main`, because Streamlit Cloud restarts the app on every commit to the branch it
runs from. For privacy, it stores the matched Bangalore place, never your raw GPS coordinates. The repo is
public, so anyone can read these files unless you make it private.

**Google Maps (`GOOGLE_MAPS_API_KEY`).** Uses Google's official Map Tiles API. In Google Cloud, create a project with
billing enabled, enable **Map Tiles API**, create an API key and restrict it to the Map Tiles API and your app's
address. Google bills usage beyond its free allowance.

**Google-like map for free (`CARTO_API_KEY`).** CARTO's *Voyager* style looks close to Google Maps. Since September
2026 CARTO requires a key for it; the key is free (up to 5M tile requests a month for non-commercial use) and arrives
by e-mail from https://carto.com/basemaps/apikey. Keep the "© OpenStreetMap contributors, © CARTO" credit visible.

Base map order: Google Maps if `GOOGLE_MAPS_API_KEY` is set, else Voyager if `CARTO_API_KEY` is set, else the
free Esri street map. OpenStreetMap is always available in the map's layer switcher.

### Live map (Streamlit)
The Predict page has an interactive map with layers you can switch on and off: **visited places** (sized by visit
count), **recent trail** (your last 8 visits in order), **you are here** (the snapped place, plus your raw GPS point and
its accuracy circle), and the **top-3 predictions** with probabilities. A ⛶ button opens it full screen. The history
pages show the visited-places map, and all tables refresh by themselves every 5 seconds.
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
  1. *Enter location*: an autocomplete list of 45 Bangalore places.
  2. *Use live location*: the browser asks permission, then the GPS fix is snapped to the nearest known place.
     Fixes outside Bangalore, or more than 3 km from any known place, are rejected with a clear message.
- **Top-3 prediction**, with probability, distance, how often *you* made that trip, and a map (Leaflet + OpenStreetMap).
  You can predict for "now" (IST) or any day and time.
- **Check in** saves a visit to your history, so new users' predictions become personal over time.
- **Admin panel**: all accounts, visit counts, the model comparison table, and each user's history, with predictions made on their behalf.

## The model

### Data (read this first)
There is **no public, verifiable dataset of individual movement traces for Bangalore**, so the training data is
**simulated** (`nextloc/simulate.py`): 300 people × 90 days, 74k visits, 45 real Bangalore places at approximate coordinates.
Each simulated person has a persona (IT professional, student or business), a home, a workplace or college chosen by
distance (gravity model), favourite spots, weekly habits (for example gym on Mon/Wed/Fri), weekend style, and random
exploration (3–12% of trips). Miheer is user #1, with a fixed routine: he lives near **Vidyapeetha Circle** (Banashankari), studies at
**BMS College of Engineering (BMSCE)**, goes to Gandhi Bazaar after college on Tue/Thu, and Lalbagh on Sunday
mornings. He steps out for lunch near college on most weekdays and has labs on most Saturday mornings, so his
two most visited places are **BMSCE (106 visits)** and **Vidyapeetha Circle (87)**, far ahead of Gandhi Bazaar (52).
On the map, the three most visited places carry a ★ label with their visit count.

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
| Global popularity (baseline) | 4.7% | 13.6% | 0.151 |
| Markov chain, global 1st order | 11.1% | 26.5% | 0.254 |
| Personal Markov, 1st order | 56.3% | 76.0% | 0.682 |
| Personal Markov + time context | 61.0% | 79.4% | 0.719 |
| **Logistic regression (selected)** | **70.0%** | **82.5%** | **0.781** |
| Random forest | 66.2% | 79.8% | 0.748 |
| Gradient boosting (HistGB) | 63.9% | 80.8% | 0.745 |

The model with the best top-3 accuracy is refit on all data and saved to `artifacts/model.joblib`.
The admin panel shows the live numbers from `artifacts/metrics.json`.

Why logistic regression beats the tree models: the personal-history features line up one-to-one with the classes
("P(user goes to place k)" → class k). A linear model uses that alignment directly, while trees have to learn it with
many splits across 45 classes.

### Limitations
- Simulated data (see above). Miheer's own test set is only ~56 trips, so his per-user score moves a few points between runs.
- Predictions cover 45 places only. Anywhere else is snapped to the nearest of them, or rejected if it's more than 3 km away.
- Live location needs HTTPS or `localhost` (a browser rule). On a LAN IP over plain HTTP, use "Enter location".
- The map needs internet access to load Leaflet and the OpenStreetMap tiles. Predictions work without it.

## Project layout
```
nextloc/      locations.py (places), simulate.py (data), features.py, models.py, train.py, predictor.py, service.py
streamlit_app.py   Streamlit version of the app (same model, accounts and data)
mapview.py         interactive map (folium/Leaflet) used by the Streamlit app
google_tiles.py    Google Maps base tiles (Map Tiles API), used when GOOGLE_MAPS_API_KEY is set
ui_style.py        styling for the Streamlit app
webapp/       app.py (Flask routes), db.py (SQLite), seed.py (admin + Miheer), ghsync.py (GitHub saving),
              supasync.py (Supabase live database), templates/, static/
supabase/     migrations/ applied to the Supabase project by its GitHub integration
docs/         LOW_LEVEL_DESIGN.md
data/training/  readable training data (written by nextloc/export.py)
artifacts/    model.joblib, metrics.json
data/         miheer_sample_visits.csv (the full simulated CSV is regenerated by training)
tests/        pytest suite
```
