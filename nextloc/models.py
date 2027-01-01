"""Candidate models, all exposing predict_proba(rows, profiles) -> (n, N_LOCATIONS)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import N, Profile, build_features


def _rownorm(m: np.ndarray) -> np.ndarray:
    s = m.sum(axis=-1, keepdims=True)
    return np.divide(m, s, out=np.zeros_like(m, dtype=float), where=s > 0)


def _exclude_current(p: np.ndarray, cur: np.ndarray) -> np.ndarray:
    p = p.copy()
    p[np.arange(len(cur)), cur] = 0
    return _rownorm(p + 1e-12)


class Popularity:
    """Baseline: the most visited places overall, ignoring context."""
    name = "Global popularity (baseline)"

    def fit(self, tr, profiles):
        self.pop = np.bincount(tr["next_loc"], minlength=N).astype(float)
        return self

    def predict_proba(self, rows, profiles):
        return _exclude_current(np.tile(self.pop, (len(rows), 1)), rows["cur_loc"].to_numpy())


class GlobalMarkov:
    """First-order Markov chain over all users: P(next | current)."""
    name = "Markov chain (global, 1st order)"

    def fit(self, tr, profiles):
        self.G = Profile().add(tr)
        return self

    def predict_proba(self, rows, profiles):
        cur = rows["cur_loc"].to_numpy()
        return _exclude_current(_rownorm(self.G.T[cur] + 0.01), cur)


class PersonalMarkov:
    """Per-user Markov chain with time-of-day context, interpolated with global
    statistics (Jelinek-Mercer style smoothing). With use_time=False it only
    conditions on the current location."""

    def __init__(self, use_time: bool = True, k: float = 3.0):
        self.use_time = use_time
        self.k = k
        self.name = "Personal Markov + time context" if use_time else "Personal Markov (1st order)"

    def fit(self, tr, profiles):
        self.G = Profile().add(tr)
        return self

    def predict_proba(self, rows, profiles):
        cur = rows["cur_loc"].to_numpy()
        w, b = rows["weekend"].to_numpy(), rows["bucket"].to_numpy()
        g = _rownorm(self.G.T[cur] + 0.01)
        if self.use_time:
            g_slot = self.G.Ttb[w, b, cur]
            lam = g_slot.sum(1, keepdims=True) / (g_slot.sum(1, keepdims=True) + self.k)
            g = lam * _rownorm(g_slot) + (1 - lam) * g
        out = np.zeros((len(rows), N))
        users = rows["user_id"].to_numpy()
        empty = Profile()
        for uid in pd.unique(users):
            idx = np.flatnonzero(users == uid)
            p = profiles.get(uid, empty)
            u = p.T[cur[idx]]
            lam_u = u.sum(1, keepdims=True) / (u.sum(1, keepdims=True) + self.k)
            est = lam_u * _rownorm(u) + (1 - lam_u) * g[idx]
            if self.use_time:
                us = p.Ttb[w[idx], b[idx], cur[idx]]
                lam_s = us.sum(1, keepdims=True) / (us.sum(1, keepdims=True) + self.k)
                est = lam_s * _rownorm(us) + (1 - lam_s) * est
            out[idx] = est
        return _exclude_current(out, cur)


class SklearnModel:
    """Wraps a scikit-learn classifier trained on the engineered features."""

    def __init__(self, name: str, estimator, cold_start_frac: float = 0.1):
        self.name = name
        self.estimator = estimator
        self.cold_start_frac = cold_start_frac

    def fit(self, tr, profiles):
        X = build_features(tr, profiles, loo=True, cold_start_frac=self.cold_start_frac,
                           rng=np.random.default_rng(7))
        self.estimator.fit(X, tr["next_loc"].to_numpy())
        return self

    def predict_proba(self, rows, profiles):
        X = build_features(rows, profiles)
        p = self.estimator.predict_proba(X)
        full = np.zeros((len(rows), N))
        full[:, self.estimator.classes_] = p
        return _exclude_current(full, rows["cur_loc"].to_numpy())
