# What is inside `model.joblib`

`model.joblib` is the trained model saved in Python's binary format (joblib), so GitHub cannot show it as
text. The app loads it with `joblib.load`. This page describes what it contains.

**Selected model:** Logistic regression (multinomial), chosen because it had the best top-3 accuracy of the
7 models compared. Trained 2027-01-01 on 73,499 trips
by 300 simulated people (see [`data/training/`](../data/training/README.md)).

## Structure

```
SklearnModel                     (nextloc/models.py: turns a user's history into features, then asks the pipeline)
└── Pipeline
    ├── StandardScaler           190 means + 190 spreads, so every input is on the same scale
    └── LogisticRegression       45 destinations × 190 inputs = 8,550 weights + 45 intercepts
```

For a prediction, each destination gets a score = intercept + Σ (weight × scaled input). Softmax turns the
45 scores into probabilities that add up to 100%, and the app shows the top 3.

## The 190 inputs

| Group | Inputs | Share of the model's total weight |
|---|---|---|
| Context (place, previous place, time) | 10 | 19.1% |
| Your trips from here to each place | 45 | 17.8% |
| Your trips from here in this time slot | 45 | 22.6% |
| Your trips from here on this weekday | 45 | 18.2% |
| Your overall favourite places | 45 | 22.3% |

"Share of trips" means: of the times this person left their current place, the fraction that went to each
destination (computed from their own history, separately overall, for the time slot, and for the weekday).
Time slots: night (22-06), morning (06-12), afternoon (12-17), evening (17-22).

### The 10 most influential inputs

| # | Input | Share of total weight |
|---|---|---|
| 1 | hour (cos) | 4.6% |
| 2 | is weekend | 3.3% |
| 3 | time slot | 3.2% |
| 4 | hour (sin) | 3.0% |
| 5 | log trips from here | 1.4% |
| 6 | log trips from here in this slot | 1.3% |
| 7 | log trips from here on this weekday | 1.3% |
| 8 | share of trips from here in this slot to BMS College of Engineering (BMSCE) | 0.9% |
| 9 | share of trips from here in this slot to ITPL Whitefield | 0.9% |
| 10 | share of trips from here in this slot to Bagmane Tech Park | 0.8% |

Individually, the time inputs weigh most because they matter for every destination. As groups, the four
kinds of personal habit carry 81% of the weight: the model mostly learns **how much to
trust each kind of habit**, and uses the time to choose between them.

## Worked example

Miheer is at home (Vidyapeetha Circle) on a Monday at 08:15. The model says:

| Rank | Place | Probability |
|---|---|---|
| 1 | BMS College of Engineering (BMSCE) | 96% |
| 2 | Gandhi Bazaar | 3% |
| 3 | Jayanagar | 0% |

Inputs that pushed **BMS College of Engineering (BMSCE)** up the most:

| Input | Value | Effect on score |
|---|---|---|
| share of trips from here in this slot to BMS College of Engineering (BMSCE) | 0.92 | +5.40 |
| share of all trips to BMS College of Engineering (BMSCE) | 0.33 | +3.67 |
| hour (sin) | 0.83 | +2.67 |
| share of trips from here on this weekday to BMS College of Engineering (BMSCE) | 0.91 | +1.94 |
| previous place id | (none) | +1.36 |

## How it scored (test days never seen in training)

| Model | Top-1 | Top-3 | MRR |
|---|---|---|---|
| Logistic regression (multinomial) ✅ | 70.0% | 82.5% | 0.781 |
| Gradient boosting (HistGradientBoosting) | 63.9% | 80.8% | 0.745 |
| Random forest | 66.2% | 79.8% | 0.748 |
| Personal Markov + time context | 61.0% | 79.4% | 0.719 |
| Personal Markov (1st order) | 56.3% | 76.0% | 0.682 |
| Markov chain (global, 1st order) | 11.1% | 26.5% | 0.254 |
| Global popularity (baseline) | 4.7% | 13.6% | 0.151 |

Top-3 = the real next place was among the 3 shown. MRR = average of 1/rank of the real next place.
Full numbers: [`metrics.json`](metrics.json).
