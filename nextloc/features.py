"""Turn visit sequences into transitions and model features.

A transition is "the user is at cur_loc (came from prev_loc) and leaves at
dep_time; where do they go next?". Features combine:
  * context: current and previous location, hour of day, weekday/weekend
  * the user's own history (personal profile): how often they went from
    cur_loc to each place, overall and in the same time-of-day slot
  * global behaviour of all users (used by the Markov baselines)
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from .locations import N_LOCATIONS

N = N_LOCATIONS
NO_PREV = N  # category value used when there is no previous location
N_BUCKETS = 4  # night, morning, afternoon, evening


def time_bucket(hour: np.ndarray | int) -> np.ndarray | int:
    """0: 22-06 night, 1: 06-12 morning, 2: 12-17 afternoon, 3: 17-22 evening."""
    h = np.asarray(hour)
    b = np.where((h >= 6) & (h < 12), 1, np.where((h >= 12) & (h < 17), 2, np.where((h >= 17) & (h < 22), 3, 0)))
    return b if b.ndim else int(b)


def transitions(visits: pd.DataFrame) -> pd.DataFrame:
    """visits: user_id, location_id, arrival, departure (sorted per user)."""
    v = visits.sort_values(["user_id", "arrival"]).reset_index(drop=True)
    g = v.groupby("user_id", sort=False)
    out = pd.DataFrame({
        "user_id": v["user_id"],
        "prev_loc": g["location_id"].shift(1).fillna(NO_PREV).astype(int),
        "cur_loc": v["location_id"].astype(int),
        "next_loc": g["location_id"].shift(-1),
        "dep_time": pd.to_datetime(v["departure"]),
    })
    out = out.dropna(subset=["next_loc"])
    out["next_loc"] = out["next_loc"].astype(int)
    out = out[out["next_loc"] != out["cur_loc"]]
    return add_time_columns(out).reset_index(drop=True)


def add_time_columns(df: pd.DataFrame) -> pd.DataFrame:
    t = pd.to_datetime(df["dep_time"])
    df = df.copy()
    df["hour"] = t.dt.hour + t.dt.minute / 60.0
    df["dow"] = t.dt.day_of_week
    df["weekend"] = (df["dow"] >= 5).astype(int)
    df["bucket"] = time_bucket(t.dt.hour.to_numpy())
    return df


def context_row(user_id: str, cur_loc: int, prev_loc: int | None, when: dt.datetime) -> pd.DataFrame:
    df = pd.DataFrame([{"user_id": user_id, "cur_loc": int(cur_loc),
                        "prev_loc": NO_PREV if prev_loc is None else int(prev_loc), "dep_time": when}])
    return add_time_columns(df)


class Profile:
    """Count tables for one user (or for everyone, when used as global stats)."""

    def __init__(self):
        self.T = np.zeros((N, N))                       # cur -> next
        self.Ttb = np.zeros((2, N_BUCKETS, N, N))       # weekend, bucket, cur -> next
        self.Tdow = np.zeros((7, N, N))                 # weekday, cur -> next (weekly habits)
        self.V = np.zeros(N)                            # next-location frequency

    def add(self, tr: pd.DataFrame) -> "Profile":
        c, n = tr["cur_loc"].to_numpy(), tr["next_loc"].to_numpy()
        w, b = tr["weekend"].to_numpy(), tr["bucket"].to_numpy()
        np.add.at(self.T, (c, n), 1)
        np.add.at(self.Ttb, (w, b, c, n), 1)
        np.add.at(self.Tdow, (tr["dow"].to_numpy(), c, n), 1)
        np.add.at(self.V, n, 1)
        return self

    @property
    def n_transitions(self) -> int:
        return int(self.V.sum())


def build_profiles(tr: pd.DataFrame) -> dict[str, Profile]:
    return {uid: Profile().add(g) for uid, g in tr.groupby("user_id", sort=False)}


def _norm(m: np.ndarray) -> np.ndarray:
    s = m.sum(axis=1, keepdims=True)
    return np.divide(m, s, out=np.zeros_like(m), where=s > 0)


def build_features(rows: pd.DataFrame, profiles: dict[str, Profile], loo: bool = False,
                   cold_start_frac: float = 0.0, rng: np.random.Generator | None = None) -> np.ndarray:
    """Feature matrix. Columns: cur, prev, hour_sin, hour_cos, dow, weekend, bucket,
    log1p(n from cur), log1p(n from cur in slot), log1p(n from cur on weekday),
    P_user(.|cur) [N], P_user(.|cur, slot) [N], P_user(.|cur, weekday) [N], P_user(.) [N].

    loo=True removes each row's own transition from its user's counts (training rows),
    so the model never sees its own label inside the personal features.
    """
    n = len(rows)
    cur = rows["cur_loc"].to_numpy()
    w, b = rows["weekend"].to_numpy(), rows["bucket"].to_numpy()
    dow = rows["dow"].to_numpy()
    t_cur = np.zeros((n, N))
    t_slot = np.zeros((n, N))
    t_dow = np.zeros((n, N))
    v = np.zeros((n, N))
    empty = Profile()
    users = rows["user_id"].to_numpy()
    for uid in pd.unique(users):
        idx = np.flatnonzero(users == uid)
        p = profiles.get(uid, empty)
        t_cur[idx] = p.T[cur[idx]]
        t_slot[idx] = p.Ttb[w[idx], b[idx], cur[idx]]
        t_dow[idx] = p.Tdow[dow[idx], cur[idx]]
        v[idx] = p.V
    if loo:
        nxt = rows["next_loc"].to_numpy()
        ar = np.arange(n)
        t_cur[ar, nxt] -= 1
        t_slot[ar, nxt] -= 1
        t_dow[ar, nxt] -= 1
        v[ar, nxt] -= 1
    if cold_start_frac > 0:
        rng = rng or np.random.default_rng(0)
        mask = rng.random(n) < cold_start_frac
        t_cur[mask] = t_slot[mask] = t_dow[mask] = v[mask] = 0
    n_cur = t_cur.sum(1, keepdims=True)
    n_slot = t_slot.sum(1, keepdims=True)
    n_dow = t_dow.sum(1, keepdims=True)
    hour = rows["hour"].to_numpy()
    ctx = np.column_stack([
        cur, rows["prev_loc"].to_numpy(),
        np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24),
        rows["dow"].to_numpy(), w, b,
        np.log1p(n_cur), np.log1p(n_slot), np.log1p(n_dow),
    ])
    return np.hstack([ctx, _norm(t_cur), _norm(t_slot), _norm(t_dow), _norm(v)])


CATEGORICAL_COLUMNS = [0, 1]  # cur_loc, prev_loc
