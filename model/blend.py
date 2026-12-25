"""
Old model, kept for the comparison in the README: the Bayesian ratings mixed with the tree models.

log(goal rate) = c0 + c_home*home + w_bayes*bayes + w_gbm*gbm + w_forest*forest
Weights are non-negative and learned on 2011-12 to 2023-24. Seasons 2024-25 and 2025-26 are never used to fit.
Also measures whether attack ratings carry over in full against strong defences (the Clasico lesson).
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson
sys.path.insert(0, str(Path(__file__).parent))
import metrics as mt
ROOT = Path(__file__).resolve().parent.parent
HOLD = 2024
PAST = ROOT / "outputs/past_season_forecasts.csv"


def long(d, cols):
    """Two rows per match. cols: names with _lh/_la suffix handled for each model."""
    X = [np.r_[np.ones(2 * len(d))], np.r_[np.where(d.neutral, 0, .5), np.where(d.neutral, 0, -.5)]]
    for c in cols: X.append(np.r_[d[c + "_lh"], d[c + "_la"]])
    return np.array(X).T, np.r_[d.hg, d.ag]


def fit(d, cols, l2=5.0, free=False):
    X, y = long(d, cols); k = len(cols)
    p0 = np.r_[0, 0, np.full(k, 1 / k)]
    def f(b):
        eta = X @ b; lam = np.exp(eta)
        return (lam - y * eta).sum() + l2 * ((b - p0) ** 2).sum(), X.T @ (lam - y) + 2 * l2 * (b - p0)
    bd = [(None, None)] * 2 + [((None, None) if free else (0, None))] * k
    return minimize(f, p0, jac=True, bounds=bd, method="L-BFGS-B").x


def apply(d, cols, b):
    X, _ = long(d.assign(hg=0, ag=0), cols); e = X @ b
    return e[:len(d)], e[len(d):]


def score(d, lh, la, rho=0.0):
    a, b = np.exp(lh), np.exp(la)
    return dict(n=len(d), goal=mt.goal_ll(a, b, d.hg, d.ag), **mt.scores(mt.wdl(a, b, rho), d.hg, d.ag))


def fit_rho(d, lh, la):
    a, b = np.exp(np.asarray(lh)), np.exp(np.asarray(la)); hg, ag = d.hg.to_numpy(), d.ag.to_numpy()
    def nll(r):
        G = mt.grid(a, b, r); return -np.log(G[np.arange(len(d)), np.minimum(hg, 12), np.minimum(ag, 12)]).sum()
    return minimize_scalar(nll, bounds=(-.2, .1), method="bounded").x


SETS = {"Bayesian ratings": ["bayes"], "Boosted trees": ["gbm"], "Random forest": ["forest"], "Single decision tree": ["tree"],
        "Bayes + boosted": ["bayes", "gbm"], "Bayes + boosted + forest": ["bayes", "gbm", "forest"]}


def load():
    """Every forecast made for past European games, each using only what was known before it."""
    return pd.read_csv(PAST, parse_dates=["date", "cut"], keep_default_na=True)


def save():
    d = pd.read_parquet(ROOT / "cache/wf_bayes.parquet").rename(columns=dict(lh="bayes_lh", la="bayes_la"))
    d = d.join(pd.read_parquet(ROOT / "cache/wf_trees.parquet")).dropna(subset=["bayes_lh", "gbm_lh"])
    d.to_csv(PAST, index=False, float_format="%.6f")


def main():
    save(); d = load(); tr, ho = d[d.season < HOLD], d[d.season >= HOLD]; hu = ho[ho.comp == "UCL"]; rows = []
    base = tr.groupby("neutral")[["hg", "ag"]].mean()
    for name, cols in SETS.items():
        # leave one season out inside the training era
        o = [np.full(len(tr), np.nan), np.full(len(tr), np.nan)]
        for s in tr.season.unique():
            m = (tr.season == s).to_numpy(); x = apply(tr[m], cols, fit(tr[~m], cols)); o[0][m], o[1][m] = x
        b = fit(tr, cols); u = (tr.comp == "UCL").to_numpy()
        for lab, dd, lh, la in (("2011-24 all (leave-season-out)", tr, *o), ("2011-24 UCL", tr[u], o[0][u], o[1][u]),
                                ("2024-26 all (untouched)", ho, *apply(ho, cols, b)), ("2024-26 UCL", hu, *apply(hu, cols, b))):
            rows.append(dict(model=name, test=lab, **score(dd, lh, la)))
        print(name, dict(zip(["c0", "home"] + cols, b.round(3))))
    f = np.array([np.mean(mt.outcome(tr.hg, tr.ag) == k) for k in range(3)])
    for lab, dd in (("2024-26 all (untouched)", ho), ("2024-26 UCL", hu)):
        rows.append(dict(model="Always the average", test=lab, n=len(dd), **mt.scores(np.tile(f, (len(dd), 1)), dd.hg, dd.ag)))
    R = pd.DataFrame(rows); print(R.pivot(index="model", columns="test", values="logloss").round(4).to_string())
    print(R.pivot(index="model", columns="test", values="goal").round(4).to_string())
    print(R.pivot(index="model", columns="test", values="acc").round(3).to_string())
    # does attack carry over against strong defences?
    d2 = tr; att = np.r_[d2.ah, d2.aa]; dfn = np.r_[d2.da, d2.dh]; mu = np.r_[d2.mu, d2.mu]; h = np.r_[np.where(d2.neutral, 0, .5), np.where(d2.neutral, 0, -.5)]
    y = np.r_[d2.hg, d2.ag]; ac, dc = att - att.mean(), dfn - dfn.mean()
    X = np.c_[np.ones(len(y)), h, ac, dc, ac * dc]
    b = np.zeros(5)
    for _ in range(20):
        l = np.exp(X @ b); H = X.T @ (X * l[:, None]); b += np.linalg.solve(H, X.T @ (y - l))
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    print("carry-over: attack slope %.3f±%.3f, defence slope %.3f±%.3f, attack x defence %.3f±%.3f" % (b[2], se[2], b[3], se[3], b[4], se[4]))
    R.to_csv(ROOT / "outputs/backtest_past_seasons.csv", index=False)
    return d, R


if __name__ == "__main__":
    (ROOT / "outputs").mkdir(exist_ok=True); main()
