"""
Old model, kept for the comparison in the README: tree models, trained on every match before each season and tested on that season's European games.

  gbm     gradient-boosted trees (LightGBM), Poisson goals
  forest  random forest (LightGBM's rf mode), Poisson goals
  tree    one readable decision tree, mostly for explanation
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.tree import DecisionTreeRegressor
sys.path.insert(0, str(Path(__file__).parent))
from features import FEATS
ROOT = Path(__file__).resolve().parent.parent

BASE = dict(objective="poisson", verbosity=-1, num_threads=4, seed=7, max_bin=127)
GBM = dict(BASE, learning_rate=0.05, num_leaves=15, min_data_in_leaf=400, feature_fraction=0.6, bagging_fraction=0.7,
           bagging_freq=1, lambda_l2=20.0)
RF = dict(BASE, boosting="rf", num_leaves=127, min_data_in_leaf=200, feature_fraction=0.4, bagging_fraction=0.5, bagging_freq=1)


def weights(X, asof, euro_w=8.0, half_life=1500):
    """European games matter most here, and recent football is more like today's."""
    return np.where(X.euro > 0, euro_w, 1.0) * 0.5 ** ((asof - X.date).dt.days / half_life)


def fit_all(X, asof, rounds=350, first="2010-07-01", trees=200, only=("gbm", "forest", "tree")):
    tr = X[(X.date < asof) & (X.date >= first)]; w = weights(tr, asof)
    ds = lambda: lgb.Dataset(tr[FEATS], tr.y, weight=w, free_raw_data=False)
    out = {}
    if "gbm" in only: out["gbm"] = lgb.train(GBM, ds(), rounds)
    if "forest" in only: out["forest"] = lgb.train(RF, ds(), trees)
    if "tree" in only:
        out["tree"] = DecisionTreeRegressor(max_depth=5, min_samples_leaf=1500, random_state=0)
        out["tree"].fit(tr[FEATS].fillna(-9), tr.y, sample_weight=w)
    return out


def predict(m, X):
    """X: rows in home, away order. Returns log goal rates per match for each model."""
    out = {}
    for k, v in m.items():
        p = np.log(np.clip(v.predict(X[FEATS].fillna(-9) if k == "tree" else X[FEATS]), .05, 8))
        out[f"{k}_lh"], out[f"{k}_la"] = p[::2], p[1::2]
    return pd.DataFrame(out, index=X.row.to_numpy()[::2])


def walk_forward(tg, rounds=350):
    X = pd.read_parquet(ROOT / "cache/features.parquet"); res = []
    for s, g in tg.groupby("season"):
        m = fit_all(X, pd.Timestamp(f"{s}-09-01"), rounds)
        res.append(predict(m, X[X.row.isin(g.index)])); print(s, len(g), flush=True)
    return pd.concat(res)
