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

To retrain (about 2 minutes): `python -m nextloc.train`, then `python -m webapp.seed --reset`.
Run the tests with `pytest -q`.
