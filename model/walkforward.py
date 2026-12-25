"""
Old model, kept for the comparison in the README. Walk-forward predictions: for every European matchweek since 2011-12, refit the ratings on games
played before it and predict it. Nothing from the future is ever used.
"""
import sys, itertools
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from ratings import Ratings, Hyper
import metrics as mt, workbook

ROOT = Path(__file__).resolve().parent.parent
_H = None
def hist():
    global _H
    if _H is None: _H = workbook.matches()
    return _H

def season(d): return d.dt.year - (d.dt.month < 7)

def targets(comps=("UCL", "UEL", "UECL"), first=2011):
    d = hist(); d = d[d.comp.isin(comps)].copy(); d["season"] = season(d.date)
    # main tournament only (qualifiers are mid-summer), mid-September on; Covid finals in Aug 2020 dropped
    m = d.date.dt.month
    d = d[(d.season >= first) & (d.season <= 2025) & ((m >= 9) & (d.date.dt.dayofyear >= 255) | (m <= 6))]
    d["cut"] = d.date - pd.to_timedelta((d.date.dt.dayofweek - 1) % 7, unit="D")   # the Tuesday
    return d

def _one(a):
    cut, rows, hp = a
    r = Ratings(hist(), cut, hp)
    t = hist().loc[rows]
    p = r.predict(t.home, t.away, t.neutral); p.index = rows
    return p

def run(hp, tg, workers=4):
    jobs = [(c, g.index.to_numpy(), hp) for c, g in tg.groupby("cut")]
    with ProcessPoolExecutor(workers) as ex: p = pd.concat(ex.map(_one, jobs, chunksize=4))
    return tg.join(p)

def summarise(d):
    d = d.dropna(subset=["lh", "la"]); lh, la = np.exp(d.lh), np.exp(d.la)
    return dict(n=len(d), goal=mt.goal_ll(lh, la, d.hg, d.ag), **mt.scores(mt.wdl(lh, la), d.hg, d.ag))

def tune(tg):
    """One setting at a time around the default, on 2011-12 to 2023-24, every other week."""
    from dataclasses import replace
    tg = tg[tg.season <= 2023]; cuts = sorted(tg.cut.unique()); tg = tg[tg.cut.isin(cuts[::2])]
    base = Hyper(); grid_ = [base]
    for f, vals in dict(half_life=[180, 270, 540, 730], sd_team=[.2, .4], sd_league=[.3, .8], euro_w=[1, 3, 5], nb=[3, 8]).items():
        grid_ += [replace(base, **{f: v}) for v in vals]
    rows = []
    for hp in grid_:
        r = run(hp, tg); rows.append({**hp.__dict__, **summarise(r), **{f"ucl_{k}": v for k, v in summarise(r[r.comp == "UCL"]).items()}})
        pd.DataFrame(rows).to_csv(ROOT / "outputs/tuning.csv", index=False)


if __name__ == "__main__":
    tg = targets(); part = sys.argv[1] if len(sys.argv) > 1 else "all"
    if part == "tune": tune(tg)
    if part in ("all", "ratings"):
        from engine import HP
        run(HP, tg).to_parquet(ROOT / "cache/wf_bayes.parquet")
    if part in ("all", "trees"):
        import trees
        trees.walk_forward(tg).to_parquet(ROOT / "cache/wf_trees.parquet")
