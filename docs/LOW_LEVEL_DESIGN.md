# Syncromove: low-level design

Syncromove predicts where a signed-in user in Bangalore will go next and shows the **top 3** places with
probabilities. This document describes the modules, classes, data, and the two core flows: **training**
(offline, once) and **prediction** (online, on every click).

Diagrams are Mermaid, drawn by GitHub when you view this file.

---

## 1. Components

```mermaid
flowchart TB
    subgraph Browser
        direction LR
        UI["Streamlit page<br/>sign-in · Predict · History · Admin"]
        GPS["Browser geolocation<br/>(streamlit-js-eval)"]
        MAP["Leaflet map (folium)"]
    end
    subgraph Server["Streamlit server · streamlit_app.py"]
        direction LR
        AUTH["Auth<br/>werkzeug password hashes"]
        SVC["nextloc.service<br/>resolve_location · predict_for_user"]
        PRED["nextloc.predictor<br/>Predictor.top_k()"]
        SYNC["Mirrors, background threads<br/>supasync · ghsync"]
    end
    subgraph Storage
        direction LR
        MODEL[("artifacts/model.joblib")]
        DB[("SQLite instance/app.db<br/>users · visits · predictions · meta")]
        SUPA[("Supabase Postgres<br/>sm_users · sm_visits · sm_location_events")]
        GH[("GitHub live-data branch<br/>CSV, optional")]
    end
    subgraph Offline["Offline training · python -m nextloc.train"]
        direction LR
        SIM["simulate<br/>300 people × 90 days"] --> FEAT["features<br/>transitions · 190 inputs"] --> CAND["models<br/>7 candidates"] --> SEL["best top-3<br/>refit on all data"]
    end
    UI -- "username + password" --> AUTH
    GPS -- "lat, lng, accuracy" --> SVC
    UI -- "typed place, time" --> SVC
    AUTH --> DB
    SVC -- "history" --> DB
    SVC --> PRED
    PRED -- "loads" --> MODEL
    PRED -- "top 3" --> UI
    UI --> MAP
    SVC -- "rows" --> SYNC
    SYNC --> SUPA
    SYNC --> GH
    SEL -- "writes" --> MODEL
```

| Module | File | Responsibility |
|---|---|---|
| Places | `nextloc/locations.py` | 45 Bangalore places, Bangalore bounding box, haversine distance, nearest-place snapping, name lookup |
| Simulator | `nextloc/simulate.py` | Generates the training data: each `Person` has a home, work/college, food, leisure and mall spots, and weekday/weekend habits |
| Features | `nextloc/features.py` | Visits → transitions; per-user count tables (`Profile`); the 190-column feature matrix |
| Models | `nextloc/models.py` | 7 candidates behind one interface: `fit(train, profiles)`, `predict_proba(rows, profiles) → (n, 45)` |
| Training | `nextloc/train.py` | Temporal split, fit and score every candidate, pick the best, refit, save `model.joblib` + `metrics.json` |
| Export | `nextloc/export.py` | Readable copies for GitHub: `data/training/*.csv`, `artifacts/model_summary.md` |
| Predictor | `nextloc/predictor.py` | Loads the model; `top_k()` builds the user's profile from their history and ranks places |
| Service | `nextloc/service.py` | Turns GPS / typed input into a known place; gathers history; calls the predictor |
| Storage | `webapp/db.py`, `webapp/seed.py` | SQLite schema and queries; seeds `admin` and `miheer` (re-seeds Miheer if his sample file changes) |
| Mirrors | `webapp/supasync.py`, `webapp/ghsync.py` | Queue rows and write them to Supabase / GitHub in the background; restore them on startup |
| UI | `streamlit_app.py`, `ui_style.py`, `mapview.py` | Pages, theme, map layers and label placement |

---

## 2. Classes

```mermaid
classDiagram
    class Location {
        +int id
        +str name
        +str category
        +float lat
        +float lng
        +str area
    }
    class Person {
        +str user_id
        +int home
        +int anchor
        +list food, leisure, malls
        +set evening_days
        +float lunch_out_p, explore_p
        +str weekend_style
    }
    class Profile {
        +T[45][45] cur→next counts
        +Ttb[2][4][45][45] by weekend × time slot
        +Tdow[7][45][45] by weekday
        +V[45] next-place counts
        +add(transitions)
    }
    class Model {
        <<interface>>
        +name
        +fit(train, profiles)
        +predict_proba(rows, profiles) (n,45)
    }
    class Popularity
    class GlobalMarkov
    class PersonalMarkov {
        +use_time: bool
        +k = 3.0 smoothing
    }
    class SklearnModel {
        +estimator: Pipeline
        +cold_start_frac = 0.1
    }
    class Predictor {
        +model
        +metrics
        +top_k(user, history, cur, prev, when, k=3)
    }
    class SupabaseStore {
        +enabled
        +append(kind, row)
        +read(kind)
    }
    class GitHubStore {
        +enabled
        +append(kind, row)
        +read(kind)
    }
    Model <|.. Popularity
    Model <|.. GlobalMarkov
    Model <|.. PersonalMarkov
    Model <|.. SklearnModel
    Predictor --> SklearnModel : loads from model.joblib
    Predictor --> Profile : builds per request
    SklearnModel --> Profile : reads
    Person --> Location : home, anchor, spots
```

---

## 3. Data

### 3.1 Training data (offline)

Simulated, because no public dataset of real movement in Bangalore exists. Readable copies are in
[`data/training/`](../data/training/README.md).

| Field | Type | Meaning |
|---|---|---|
| `user_id` | text | `miheer` or `u0001` … `u0299` |
| `location_id` | int 0–44 | see `data/training/locations.csv` |
| `arrival`, `departure` | datetime | one stay at one place |

**73,868 visits → 73,499 transitions.** A transition is a row `(user, prev_loc, cur_loc, dep_time) → next_loc`.
Consecutive stays at the same place are not a trip and are dropped.

### 3.2 App database (SQLite, `instance/app.db`)

```mermaid
erDiagram
    users ||--o{ visits : has
    users ||--o{ predictions : has
    users {
        int id PK
        text username UK
        text full_name
        text password_hash
        text role "admin | user"
        text created_at
    }
    visits {
        int id PK
        int user_id FK
        int location_id
        text arrival "IST"
        text departure "NULL while still there"
        text source "sample | typed | live GPS"
    }
    predictions {
        int id PK
        int user_id FK
        int location_id
        text input_mode "manual | gps"
        text predicted "JSON top-3 ids"
        text created_at
    }
    meta {
        text key PK
        text value "e.g. hash of Miheer's sample file"
    }
```

### 3.3 Live database (Supabase Postgres)

Created by `supabase/migrations/*.sql`. Row Level Security is on with no policies, and the public key has no
grants, so only the server's secret key can read or write. The server role cannot delete.

```mermaid
erDiagram
    sm_users ||--o{ sm_visits : username
    sm_users ||--o{ sm_location_events : username
    sm_users {
        text username PK
        text full_name
        text role
        text password_hash
        timestamptz created_at
    }
    sm_visits {
        bigint id PK
        text username
        int location_id
        text location
        float lat
        float lng
        timestamptz arrival "unique with username"
        text source
    }
    sm_location_events {
        bigint id PK
        timestamptz created_at
        text username
        text input "typed | live GPS"
        text location
        float gps_lat "raw browser fix"
        float gps_lng
        float gps_accuracy_m
        float snapped_km
        text pred_1
        float p_1
        text pred_2
        float p_2
        text pred_3
        float p_3
    }
```

Views: `sm_live_locations` (all events, newest first) and, per user, `sm_user_<username>_visits` and
`sm_user_<username>_locations`. A trigger on `sm_users` creates a user's pair when their account is inserted.

---

## 4. Training (offline)

```mermaid
flowchart TD
    A["simulate.generate(300 users, 90 days, seed 42)"] --> B["features.transitions()<br/>73,499 trips"]
    B --> C{"Temporal split<br/>by departure date"}
    C -->|"before 2026-11-12 (80%)"| D["train: 58,887 trips"]
    C -->|"on/after 2026-11-12 (20%)"| E["test: 14,612 trips"]
    D --> F["build_profiles(train)<br/>one Profile per user"]
    F --> G["fit each of 7 candidates"]
    G --> H["predict_proba(test) with<br/>profiles from TRAIN only"]
    E --> H
    H --> I["score: top-1, top-3, MRR<br/>+ Miheer's own top-3"]
    I --> J["select best by top-3, then MRR"]
    J --> K["refit winner on ALL trips"]
    K --> L["model.joblib + metrics.json"]
    L --> M["export: data/training/, model_summary.md"]
```

### 4.1 Features (190 per trip), `features.build_features`

| Columns | Count | Content |
|---|---|---|
| 0–1 | 2 | current place id, previous place id (45 = none) |
| 2–3 | 2 | hour of departure as sin/cos (so 23:00 and 00:00 are close) |
| 4–6 | 3 | weekday 0–6, weekend flag, time slot (night 22–06, morning 06–12, afternoon 12–17, evening 17–22) |
| 7–9 | 3 | log(1 + number of the user's past trips from here): overall, in this slot, on this weekday |
| 10–54 | 45 | P_user(next = j \| here): share of the user's trips from here that went to each place j |
| 55–99 | 45 | the same, restricted to this weekend/weekday × time slot |
| 100–144 | 45 | the same, restricted to this weekday |
| 145–189 | 45 | P_user(next = j): the user's overall favourite destinations |

Two safeguards against the model cheating or overfitting:
* **Leave-one-out** (`loo=True`): for each training row, that row's own trip is subtracted from the user's
  counts, so the label never leaks into its own features.
* **Cold start** (`cold_start_frac=0.1`): 10% of training rows have all personal features zeroed, so the
  model also learns what to do for a new user with no history.

### 4.2 Candidate algorithms, `nextloc/models.py`

| Model | How it predicts | Top-1 | Top-3 | MRR |
|---|---|---|---|---|
| **Logistic regression (multinomial)** ✅ | StandardScaler → softmax over 45 places on the 190 features | **70.0%** | **82.5%** | **0.781** |
| Gradient boosting (HistGradientBoosting) | 300 boosted trees, 15 leaves, L2 = 1.0 | 63.9% | 80.8% | 0.745 |
| Random forest | 150 trees, depth ≤ 18 | 66.2% | 79.8% | 0.748 |
| Personal Markov + time | P_user(next \| here, slot), smoothed with λ = n / (n + 3) toward the user's overall, then everyone's | 61.0% | 79.4% | 0.719 |
| Personal Markov | P_user(next \| here), smoothed toward the global chain | 56.3% | 76.0% | 0.682 |
| Global Markov | P(next \| here) over all users | 11.1% | 26.5% | 0.254 |
| Popularity | most visited places overall | 4.7% | 13.6% | 0.151 |

Every model sets P(current place) = 0 and renormalises, because "stay here" is not a trip.
Metrics are on the 14,612 test trips, from days the models never saw. Miheer's own top-3: 89.1%.

---

## 5. Prediction (online)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as streamlit_app.predict_page
    participant S as service
    participant DB as SQLite
    participant P as Predictor.top_k
    participant M as model.joblib
    participant Q as Mirrors (background)

    U->>UI: pick a place, or Share my live location (lat, lng, ±m)
    U->>UI: Predict (time = now IST, or chosen date/time)
    UI->>S: resolve_location(lat, lng) or (name)
    alt GPS
        S->>S: in Bangalore box? nearest of 45 places (haversine) ≤ 3 km?
    else typed
        S->>S: exact or partial name match
    end
    S-->>UI: Location + info, or ValueError shown to the user
    UI->>S: predict_for_user(user, place, time)
    S->>DB: last 2 visits → previous place, plus full visit history
    S->>P: top_k(user, history, cur, prev, when, k=3)
    P->>P: history → transitions → Profile (counts)
    P->>P: context_row → build_features → 1 × 190
    P->>M: predict_proba → 45 probabilities
    M-->>P: probabilities (current place set to 0)
    P-->>UI: top 3 with probability, distance, past trips from here
    UI->>DB: INSERT predictions
    UI->>Q: events row (place, raw GPS, top 3)
    opt Save to my history (on by default)
        UI->>DB: check_in: close the open visit, insert the new one
        UI->>Q: visits row
    end
    Q-->>Q: batch every 0.5 s → Supabase REST (and GitHub if set)
    UI-->>U: ranked list 01/02/03, map with visited, you-are-here and predicted places
```

The check-in is saved **after** predicting, so a prediction never uses the visit it is predicting from.

### 5.1 Worked example

Miheer at Vidyapeetha Circle on a Monday at 08:15 → **BMSCE 96%**, Gandhi Bazaar 3%, Jayanagar <1%.
The largest push comes from "share of his trips from here in the morning that went to BMSCE" = 0.92.
[`artifacts/model_summary.md`](../artifacts/model_summary.md) shows the full breakdown.

---

## 6. Cross-cutting details

| Concern | Design |
|---|---|
| Auth | `werkzeug` salted password hashes; `st.session_state.uid` holds the signed-in user; `role` = `admin` unlocks the Admin page and predicting for other users |
| Time | All app times are IST (`Asia/Kolkata`) without offset; Supabase stores `timestamptz` with `+05:30` |
| GPS | Only inside 12.70–13.30 N, 77.35–77.90 E; snapped to the nearest of 45 places if within 3 km, otherwise refused with a message |
| Caching | `st.cache_resource` for the model, DB init and mirror clients; live tables refresh every 5 s with `st.fragment` |
| Mirrors | `append()` only queues; a daemon thread batches, retries 5xx up to 3 times, records errors in `status` so the Admin page can show them; a broken mirror never blocks the app |
| Restart | On startup `restore_into_db` reloads accounts and visits from each enabled mirror, deduplicating on (user, arrival) |
| Secrets | `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `GITHUB_TOKEN`, map keys: Streamlit Secrets only, never in the repo |

---

## 7. Known limitations

* **Simulated training data.** Accuracy measures how well the model learns simulated routines; real data
  would score lower. Real visits in the same 4 columns can be dropped in and retrained without code changes.
* **Place ids are fed to logistic regression as numbers** (columns 0–1). The number itself is meaningless to a
  linear model; the predictions work because the 180 personal-habit columns carry the information. One-hot
  encoding those two columns is the clean fix and would be worth testing.
* **45 fixed places.** Anywhere more than 3 km from all of them cannot be used as a starting point, and the
  model can never predict a place outside the list.
* **No continuous tracking.** Location is read when the user clicks; there is no background GPS trail.
* **SQLite on Streamlit Cloud can be wiped** on restart; Supabase is what makes accounts and visits durable.
