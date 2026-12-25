"""
Step 4. The forecast model: goal ratings plus the chance-creation numbers of the two team profiles.

    log(goals) = base + Europe + venue + a * goal ratings + b1..b6 * log(expected goals, shots, box touches, ... against this opponent)

Every expected number already sets one club's profile against the other's: what A usually creates and what B usually allows,
fair to the opponents both have faced. The weights are learned on league and European games of past seasons.
A last step stretches the gap between the two sides, because the raw formula is a little too cautious about favourites.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import minimize_scalar
sys.path.insert(0, str(Path(__file__).parent))
import metrics as mt
from style_history import CHANCES
ROOT = Path(__file__).resolve().parent.parent; FILE = ROOT / "outputs/weights.json"
EURO_W, RIDGE, RHO = 3.0, 100.0, -.0164


def table():
    """Two rows per past game, with what was known the week before."""
    d = pd.read_parquet(ROOT / "cache/style_expected.parquet").join(pd.read_parquet(ROOT / "cache/bayes_expected.parquet")); d["year"] = d.date.dt.year - (d.date.dt.month < 7)
    return d[d.eta.notna() & (d.groupby("match_id").eta.transform("count") == 2)].reset_index(drop=True)


def inputs(d, p):
    """Design matrix. A club with no style data gets what its goal ratings suggest."""
    base = np.c_[np.ones(len(d)), d.europe, d.venue, d.eta]; Z = []
    for k in CHANCES:
        q = p["chance"][k]; guess = q["at0"] + q["slope"] * d.eta.to_numpy(); v = np.log(d[k].clip(lower=q["floor"]).to_numpy(float))
        Z.append((np.where(np.isnan(v), guess, v) - q["mean"]) / q["sd"])
    return np.c_[base, np.array(Z).T]


def fit(d):
    p = dict(chance={})
    for k in CHANCES:
        x = d[k]; f = float(x.quantile(.005)); v = np.log(x.clip(lower=f)); ok = v.notna(); s, a = np.polyfit(d.eta[ok], v[ok], 1); p["chance"][k] = dict(floor=f, mean=float(v.mean()), sd=float(v.std()), slope=float(s), at0=float(a))
    X = inputs(d, p); y = d.scored.to_numpy(float); w = np.where(d.europe > 0, EURO_W, 1.0); pen = np.r_[np.full(4, 1e-6), np.full(len(CHANCES), RIDGE)]; b = np.zeros(X.shape[1]); b[3] = 1
    for _ in range(20):
        l = np.exp(np.clip(X @ b, -4, 2.5)); s = np.linalg.solve((X * (w * l)[:, None]).T @ X + np.diag(pen), X.T @ (w * (y - l)) - pen * b); b += s
        if np.abs(s).max() < 1e-7: break
    p["b"] = b.tolist(); h, a, o = pairs(d); e = X @ b; wh = w[h]; ix = np.arange(len(h))
    p["stretch"] = float(minimize_scalar(lambda k: -(wh * np.log(mt.wdl(*np.exp(widen(e[h], e[a], k)), RHO)[ix, o])).sum(), bounds=(.7, 1.4), method="bounded").x); return p


def widen(lh, la, k): m, s = (lh + la) / 2, (lh - la) / 2 * k; return np.array([m + s, m - s])


def pairs(d):
    """Row numbers of the home and away side of each game, and the outcome."""
    home = np.flatnonzero((d.venue > 0) | ((d.venue == 0) & (d.team < d.opp))); at = pd.Series(np.arange(len(d)), index=pd.MultiIndex.from_frame(d[["match_id", "team"]]))
    x = d.iloc[home]; away = at.reindex(pd.MultiIndex.from_frame(x[["match_id", "opp"]])).to_numpy(int); return home, away, mt.outcome(x.scored.to_numpy(), x.allowed.to_numpy())


def rates(p, d):
    """Log goal rates (home, away) for each game in d."""
    e = inputs(d, p) @ np.array(p["b"]); h, a, _ = pairs(d); return (*widen(e[h], e[a], p["stretch"]), h)


def load(): return json.load(open(FILE))


def past(d, seasons=(2022, 2023, 2024, 2025)):
    """European games of past seasons, each forecast with weights learned on earlier seasons only."""
    out = []
    for y in seasons:
        x = d[d.year == y].reset_index(drop=True); lh, la, h = rates(fit(d[d.year < y]), x); q = x.iloc[h]; P = mt.wdl(np.exp(lh), np.exp(la), RHO)
        out.append(pd.DataFrame(dict(season=y, date=q.date, competition=q.comp, home=q.team, away=q.opp, home_goals=q.scored, away_goals=q.allowed, win=P[:, 0], draw=P[:, 1], loss=P[:, 2], europe=q.europe, match_id=q.match_id)))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    d = table(); q = past(d); q[q.europe > 0].drop(columns=["europe", "match_id"]).to_csv(ROOT / "outputs/past_european_games.csv", index=False, float_format="%.4f")
    p = fit(d[d.year < 2026]); p["learned_on"] = "league and European games, August 2021 to June 2026"; json.dump(p, open(FILE, "w"), indent=1)
    print("weights", dict(zip(["base", "Europe", "venue", "goal ratings", *CHANCES], np.round(p["b"], 3))), "stretch", round(p["stretch"], 3))
