"""
Step 3. What each side was expected to do on every style number, in every game since August 2021.

The ratings behind them are refitted every week on games before that week, so nothing from the future is used.
Only needed when the weights are learned again (rebuild.sh). Output: cache/style_expected.parquet, one row per club per game: what it was expected to do against that opponent.
Also cache/bayes_expected.parquet: the goal ratings' forecast for the same games, leagues included.
"""
import os, sys, time
from multiprocessing import get_context
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import profile_metrics as PM, profile_ratings as R, style_names, workbook as W
FIRST = pd.Timestamp("2021-08-01"); TMP = W.ROOT / "cache/style_expected"
CHANCES = ("goals", "npxg", "shots", "box_touches", "big_chances", "shot_quality")     # the ones the forecast uses; --all adds the rest, for test_style.py


def games(full=False):
    """One row per club per game, with match_history club names. The forecast reads the chances_by_game sheet; full = every style number."""
    g = PM.games() if full else PM.games(W.table("chances_by_game")); o = style_names.link(g, W.matches())
    for c in ("team", "opp"): g[c] = g[c].map(o).fillna(g[c])
    home = g[g.europe == 0].groupby("team").comp.last(); g["league"], g["opp_league"] = (g[c].map(home).fillna("other league") for c in ("team", "opp"))
    return g


def expected(f, x):
    """Expected number for each row of x, without error bars. A club never seen counts as its league's average."""
    b, at = f.b, f.at; z = np.zeros(len(x)); get = lambda blk, c: x[c].map(at[blk]).map(lambda i: b[int(i)] if i == i else np.nan)
    z += b[at["fixed"]["venue"]] * x.venue.to_numpy()
    if f.zero_sum: z += (get("lg_for", "league").fillna(0) + get("for", "team").fillna(0) - get("lg_for", "opp_league").fillna(0) - get("for", "opp").fillna(0)).to_numpy()
    else: z += b[at["fixed"]["one"]] + b[at["fixed"]["europe"]] * x.europe.to_numpy() + sum(get(k, c).fillna(0) for k, c in (("lg_for", "league"), ("for", "team"), ("comp", "comp"), ("lg_ag", "opp_league"), ("ag", "opp"))).to_numpy()
    seen = x.team.isin(at["for"]) & x.opp.isin(at["for"]); return np.where(seen, f.centre + f.s * z, np.nan)


def outlook(g, asof, x):
    """What each side of the games in x should create, going by the profiles on day asof."""
    out = {}
    for k in CHANCES:
        m = next(y for y in PM.METRICS if y.key == k); f = R.Fit(PM.observed(g, m, pd.Timestamp(asof)), m.zero_sum, rounds=30); out[k] = expected(f, x)
    return x.assign(**out)


def one(key):
    """One number, week by week."""
    m = next(x for x in PM.METRICS if x.key == key); start, out = None, []
    for cut, x in WEEKS:
        d = PM.observed(G, m, cut)
        if d is None or not len(d): continue
        f = R.Fit(d, m.zero_sum, rounds=3 if start else 30, start=start); start = (f.var, f.ve); out.append(pd.Series(expected(f, x), index=x.index))
    return pd.concat(out).rename(key).to_frame().to_parquet(TMP / f"{key}.parquet") or key


def goal_ratings(a):
    from engine import HP
    from ratings import Ratings
    cut, x = a; r = Ratings(M, cut, HP); T = r.table(); e = x.europe.to_numpy() > 0; c = {k: i for i, k in enumerate(r.countries)}
    mu = np.array([r.b[r.i_mue] if y else r.b[r.o["mu"] + c.get(T.country.get(t), 0)] for y, t in zip(e, x.team)]); he = np.where(e, r.b[r.i_he], r.b[r.i_hd])
    return pd.DataFrame(dict(eta=mu + he * x.venue.to_numpy() + T.att.reindex(x.team).to_numpy() - T.dfn.reindex(x.opp).to_numpy()), index=x.index)


def main():
    global G, WEEKS, M
    TMP.mkdir(parents=True, exist_ok=True); t = time.time(); G = games("--all" in sys.argv); M = W.matches(); g = G[G.date >= FIRST]; tue = g.date - pd.to_timedelta((g.date.dt.dayofweek - 1) % 7, unit="D"); WEEKS = [(c, x) for c, x in g.groupby(tue)]
    print(len(g), "rows,", len(WEEKS), "weeks", flush=True); keys = [m.key for m in PM.METRICS if PM.observed(G, m) is not None and ("--all" in sys.argv or m.key in CHANCES)]
    with get_context("fork").Pool(4) as p:
        if "--style-only" not in sys.argv: pd.concat(p.map(goal_ratings, WEEKS, chunksize=4)).to_parquet(W.ROOT / "cache/bayes_expected.parquet"); print("goal ratings", round(time.time() - t), flush=True)
        for k in p.imap_unordered(one, keys): print(k, round(time.time() - t), flush=True)
    d = G[["match_id", "date", "season", "comp", "team", "opp", "league", "opp_league", "europe", "venue"]].assign(scored=G.goals, allowed=G.goals_against).loc[g.index]
    d.join([pd.read_parquet(TMP / f"{k}.parquet") for k in keys]).to_parquet(W.ROOT / "cache/style_expected.parquet")


if __name__ == "__main__":
    main()
