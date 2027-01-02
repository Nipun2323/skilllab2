# Training data

The model was trained on **73,868 visits** by **300 people** over 90 days in Bangalore
(2026-09-01 onwards). Each visit is one stay at one place, with arrival and departure times.

> **This data is simulated.** No public dataset of real people's movements in Bangalore exists, so
> `nextloc/simulate.py` generates realistic routines (home, work or college, lunch, evening outings,
> weekends). Accuracy figures measure how well the model learns these routines, not real behaviour.

Click any file below: GitHub shows it as a searchable table.

## Files

| File | What it is |
|---|---|
| [`locations.csv`](locations.csv) | The 45 places the model knows: id, name, category, area, latitude, longitude |
| [`people.csv`](people.csv) | The 300 simulated people: home, work or college, favourite spots, habits |
| [`miheer_training_examples.csv`](miheer_training_examples.csv) | Miheer's 322 trips exactly as the model learns them (from → next), with the train/test split |
| `visits/visits_NN.csv` | Every visit, split by user into files GitHub can display (below) |

### All visits

| File | Users | People | Rows | Size |
|---|---|---|---|---|
| [`visits/visits_01.csv`](visits/visits_01.csv) | miheer … u0027 | 28 | 7,095 | 462 KB |
| [`visits/visits_02.csv`](visits/visits_02.csv) | u0028 … u0056 | 29 | 7,121 | 465 KB |
| [`visits/visits_03.csv`](visits/visits_03.csv) | u0057 … u0085 | 29 | 7,173 | 465 KB |
| [`visits/visits_04.csv`](visits/visits_04.csv) | u0086 … u0114 | 29 | 7,186 | 466 KB |
| [`visits/visits_05.csv`](visits/visits_05.csv) | u0115 … u0143 | 29 | 7,016 | 457 KB |
| [`visits/visits_06.csv`](visits/visits_06.csv) | u0144 … u0172 | 29 | 7,167 | 459 KB |
| [`visits/visits_07.csv`](visits/visits_07.csv) | u0173 … u0202 | 30 | 7,240 | 467 KB |
| [`visits/visits_08.csv`](visits/visits_08.csv) | u0203 … u0231 | 29 | 7,220 | 469 KB |
| [`visits/visits_09.csv`](visits/visits_09.csv) | u0232 … u0260 | 29 | 7,057 | 457 KB |
| [`visits/visits_10.csv`](visits/visits_10.csv) | u0261 … u0289 | 29 | 7,031 | 459 KB |
| [`visits/visits_11.csv`](visits/visits_11.csv) | u0290 … u0299 | 10 | 2,562 | 166 KB |

Columns: `user_id`, `location_id` (see `locations.csv`), `location`, `arrival`, `departure`,
`stay_minutes`, `weekday`.

## How the visits become training examples

A **transition** is one trip: "the person was at *A* (having come from *P*), left at time *t*, and went
to *B*". The model learns to predict *B* from *A*, *P*, *t* and the person's own history.

* 73,868 visits → **73,499 transitions** (a trip needs a next visit; staying put is not a trip)
* **Temporal split:** trips before **2026-11-12** train the model (58,887); trips on or after it
  test it (14,612). The model is always judged on days it has never seen.

Regenerate everything with `python -m nextloc.train` (the same seed gives identical data).
