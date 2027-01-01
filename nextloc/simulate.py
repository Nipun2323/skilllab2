"""Synthetic mobility traces for Bangalore.

There is no public, verifiable dataset of individual movement traces for
Bangalore, so we simulate one. Each simulated person has a persona, a home, a
work/college anchor and a handful of favourite places chosen with a gravity
model (nearby places are more likely). Daily routines depend on weekday vs
weekend and on per-person habits (e.g. gym on Mon/Wed/Fri), plus random
exploration so the data is not trivially predictable.

Every visit is a row: user_id, location_id, arrival, departure.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import locations as L

START_DATE = dt.date(2026, 9, 1)


@dataclass
class Person:
    user_id: str
    name: str
    persona: str
    home: int
    anchor: int  # workplace or college
    food: list[int]
    leisure: list[int]
    malls: list[int]
    evening_days: set[int]  # weekdays with a regular evening outing
    evening_place: int
    lunch_out_p: float
    explore_p: float
    weekend_style: str  # "homebody" | "social" | "outdoors"
    extra: dict = field(default_factory=dict)


def _gravity_pick(rng, origin: int, candidates: list[int], k: int, beta: float = 1.6) -> list[int]:
    o = L.LOCATIONS[origin]
    cands = [c for c in candidates if c != origin]
    d = np.array([L.distance_km(o, L.LOCATIONS[c]) for c in cands])
    w = 1.0 / (d + 1.0) ** beta
    w /= w.sum()
    k = min(k, len(cands))
    return list(rng.choice(cands, size=k, replace=False, p=w))


def _ids(cat: str) -> list[int]:
    return [loc.id for loc in L.by_category(cat)]


FOOD_LIKE = _ids(L.FOOD) + _ids(L.COMMERCIAL) + [L.BY_NAME["koramangala"].id, L.BY_NAME["indiranagar"].id]
LEISURE_LIKE = _ids(L.LEISURE) + _ids(L.WORSHIP)


def random_person(rng, idx: int) -> Person:
    persona = rng.choice(["it_professional", "student", "business"], p=[0.6, 0.2, 0.2])
    home = int(rng.choice(_ids(L.RESIDENTIAL)))
    if persona == "it_professional":
        anchor = _gravity_pick(rng, home, _ids(L.TECH_PARK), 1, beta=1.2)[0]
    elif persona == "student":
        anchor = _gravity_pick(rng, home, _ids(L.EDUCATION), 1, beta=0.8)[0]
    else:
        anchor = _gravity_pick(rng, home, _ids(L.COMMERCIAL), 1, beta=1.0)[0]
    n_days = int(rng.integers(1, 4))
    evening_days = set(int(d) for d in rng.choice(5, size=n_days, replace=False))
    food = _gravity_pick(rng, home, FOOD_LIKE, 3)
    return Person(
        user_id=f"u{idx:04d}",
        name=f"Sim User {idx}",
        persona=str(persona),
        home=home,
        anchor=int(anchor),
        food=[int(x) for x in food],
        leisure=[int(x) for x in _gravity_pick(rng, home, LEISURE_LIKE, 2)],
        malls=[int(x) for x in _gravity_pick(rng, home, _ids(L.MALL), 2)],
        evening_days=evening_days,
        evening_place=int(rng.choice(food + _gravity_pick(rng, home, _ids(L.MALL), 1))),
        lunch_out_p=float(rng.uniform(0.05, 0.4)),
        explore_p=float(rng.uniform(0.03, 0.12)),
        weekend_style=str(rng.choice(["homebody", "social", "outdoors"])),
    )


def miheer() -> Person:
    """The sample user: a BMSCE student who lives near Vidyapeetha Circle (Banashankari).
    His two most visited places are college (BMSCE) and home (Vidyapeetha Circle): he is at BMSCE
    twice on most weekdays (he steps out for lunch and comes back) and on most Saturday mornings for labs."""
    n = L.BY_NAME
    return Person(
        user_id="miheer",
        name="Miheer",
        persona="student",
        home=n["vidyapeetha circle"].id,
        anchor=n["bms college of engineering (bmsce)"].id,
        food=[n["gandhi bazaar"].id, n["vv puram food street"].id, n["jayanagar"].id],
        leisure=[n["lalbagh botanical garden"].id, n["cubbon park"].id],
        malls=[n["nexus koramangala (forum)"].id, n["mantri square mall"].id],
        evening_days={1, 3},  # Tue, Thu: Gandhi Bazaar with friends after college
        evening_place=n["gandhi bazaar"].id,
        lunch_out_p=0.7,
        explore_p=0.05,
        weekend_style="social",
        extra={"sunday_morning": n["lalbagh botanical garden"].id,
               "saturday_college": (n["bms college of engineering (bmsce)"].id, 0.8)},
    )


def _t(day: dt.date, hour: float, rng, jitter_min: float = 20) -> dt.datetime:
    minutes = hour * 60 + rng.normal(0, jitter_min)
    minutes = float(np.clip(minutes, 0, 24 * 60 - 1))
    return dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=minutes)


def _day_plan(p: Person, day: dt.date, rng) -> list[tuple[int, float, float]]:
    """Return [(location, arrive_hour, depart_hour)] for one day, excluding the overnight home stay."""
    wd = day.weekday()
    plan: list[tuple[int, float, float]] = []

    def explore_or(loc: int) -> int:
        if rng.random() < p.explore_p:
            return int(rng.integers(0, L.N_LOCATIONS))
        return loc

    if wd < 5:
        skip_work = rng.random() < (0.05 if p.persona != "student" else 0.12)
        if not skip_work:
            start = 9.3 if p.persona != "student" else 8.5
            if rng.random() < 0.12:
                plan.append((explore_or(int(rng.choice(p.food))), start - 1.0, start - 0.4))
            lunch = rng.random() < p.lunch_out_p
            if lunch:
                plan.append((p.anchor, start, 12.8))
                near_work = _gravity_pick(rng, p.anchor, FOOD_LIKE, 1, beta=2.5)[0]
                plan.append((explore_or(int(near_work)), 13.1, 14.0))
                plan.append((p.anchor, 14.3, 18.3 if p.persona != "student" else 16.0))
            else:
                plan.append((p.anchor, start, 18.5 if p.persona != "student" else 16.0))
            if wd in p.evening_days and rng.random() < 0.85:
                plan.append((explore_or(p.evening_place), 19.2, 21.3))
            elif rng.random() < 0.15:
                plan.append((explore_or(int(rng.choice(p.food + p.malls))), 19.5, 21.5))
        else:
            if rng.random() < 0.5:
                plan.append((explore_or(int(rng.choice(p.malls + p.food))), 13.0, 16.0))
        # rare errands
        if rng.random() < 0.01:
            plan.insert(0, (L.BY_NAME["manipal hospital (old airport rd)"].id, 8.0, 8.8))
    else:
        if "sunday_morning" in p.extra and wd == 6 and rng.random() < 0.8:
            plan.append((p.extra["sunday_morning"], 7.0, 9.0))
        sat_college = "saturday_college" in p.extra and wd == 5 and rng.random() < p.extra["saturday_college"][1]
        if sat_college:  # Saturday lab, then the usual weekend outings in the afternoon
            plan.append((p.extra["saturday_college"][0], 9.0, 13.0))
        style = p.weekend_style
        n_trips = {"homebody": rng.choice([0, 1, 1, 2]), "social": rng.choice([1, 2, 2, 3]),
                   "outdoors": rng.choice([1, 2, 2])}[style]
        hour = 14.0 if sat_college else 11.0
        for _ in range(int(n_trips)):
            if style == "outdoors":
                pool = p.leisure * 2 + p.food
            elif style == "social":
                pool = p.food * 2 + p.malls + p.leisure
            else:
                pool = p.malls + p.food
            loc = explore_or(int(rng.choice(pool)))
            dur = float(rng.uniform(1.5, 3.0))
            plan.append((loc, hour, hour + dur))
            hour += dur + float(rng.uniform(0.5, 2.0))
            if hour > 21:
                break
    # Occasional long-distance travel from home.
    if rng.random() < 0.015:
        travel = L.BY_NAME["kempegowda international airport"].id if rng.random() < 0.6 else \
            L.BY_NAME["ksr bengaluru city station (majestic)"].id
        plan.append((travel, 21.8, 22.6))
    # Merge consecutive duplicates (explore could pick the same place twice).
    merged: list[tuple[int, float, float]] = []
    for loc, a, d in plan:
        if merged and merged[-1][0] == loc:
            merged[-1] = (loc, merged[-1][1], d)
        else:
            merged.append((loc, a, d))
    return merged


def simulate_person(p: Person, n_days: int, rng) -> list[dict]:
    rows: list[dict] = []
    home_arrival = dt.datetime.combine(START_DATE, dt.time()) - dt.timedelta(hours=2)
    for i in range(n_days):
        day = START_DATE + dt.timedelta(days=i)
        plan = _day_plan(p, day, rng)
        plan = [(loc, a, d) for loc, a, d in plan if loc != p.home]
        if not plan:
            continue
        first_arrival = _t(day, plan[0][1], rng)
        rows.append({"user_id": p.user_id, "location_id": p.home,
                     "arrival": home_arrival, "departure": first_arrival - dt.timedelta(minutes=30)})
        prev_dep = None
        for j, (loc, a, d) in enumerate(plan):
            arr = first_arrival if j == 0 else max(_t(day, a, rng), prev_dep + dt.timedelta(minutes=15))
            dep = max(_t(day, d, rng), arr + dt.timedelta(minutes=30))
            rows.append({"user_id": p.user_id, "location_id": loc, "arrival": arr, "departure": dep})
            prev_dep = dep
        home_arrival = prev_dep + dt.timedelta(minutes=40)
    if rows:
        rows.append({"user_id": p.user_id, "location_id": p.home, "arrival": home_arrival,
                     "departure": home_arrival + dt.timedelta(hours=10)})
    return rows


def generate(n_users: int = 300, n_days: int = 90, seed: int = 42) -> tuple[pd.DataFrame, list[Person]]:
    rng = np.random.default_rng(seed)
    people = [miheer()] + [random_person(rng, i) for i in range(1, n_users)]
    rows: list[dict] = []
    for p in people:
        rows.extend(simulate_person(p, n_days, rng))
    df = pd.DataFrame(rows).sort_values(["user_id", "arrival"]).reset_index(drop=True)
    return df, people
