"""
Test: does playing style help forecast games the model hasn't seen?

Every version learns on earlier seasons and is scored on the next one, 2022-23 to autumn 2026. Leagues and Europe.
Needs all 35 style numbers per game: python model/style_history.py --all (about 9 minutes, needs the full style data).
Writes outputs/style_tests.csv and outputs/style_vs_draft.csv.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd, lightgbm as lgb
sys.path.insert(0, str(Path(__file__).parent))
import blend, chances as C, metrics as mt, profile_metrics as PM
OUT = C.ROOT / "outputs"; YEARS = range(2022, 2027)
# where one side's strength meets the other's weakness; opp_ = the opponent's own number
CLASHES = [("pressing", "opp_press_resistance"), ("pressing", "opp_passes_per_spell"), ("speed", "opp_def_height"), ("counter_xg", "opp_touch_height"), ("crosses", "aerials"),
           ("set_piece_xg", "aerials"), ("high_wins", "opp_long_balls"), ("take_ons", "opp_duels"), ("long_balls", "opp_pressing"), ("passes_per_spell", "opp_pressing"),
           ("possession", "opp_ball_win_height"), ("fast_attacks", "opp_touch_height"), ("box_touches", "opp_def_height"), ("territory", "opp_fast_attacks")]


def data():
    d = C.table(); K = [m.key for m in PM.METRICS]; more = [pd.read_parquet(C.ROOT / f"cache/style_expected/{k}.parquet")[k] for k in K if k not in d]
    raw = pd.read_parquet(C.ROOT / "cache/style_expected.parquet")[["match_id", "team"]].join(more); d = d.merge(raw, on=["match_id", "team"])
    d = d.merge(d[["match_id", "team"] + K].rename(columns={"team": "opp", **{k: f"opp_{k}" for k in K}}), on=["match_id", "opp"])
    ok = d[K].notna().all(axis=1) & d[[f"opp_{k}" for k in K]].notna().all(axis=1); d = d[ok.groupby(d.match_id).transform("all")].reset_index(drop=True)
    Z = d[K + [f"opp_{k}" for k in K]]; Z = ((Z - Z.mean()) / Z.std()).clip(-2.5, 2.5)
    for a, b in CLASHES: d[f"{a} x {b}"] = Z[a] * Z[b]
    for k in C.CHANCES: d[f"log {k}"] = np.log(d[k].clip(lower=d[k].quantile(.005)))
    return d, K


def poisson(X, y, w, pen):
    b = np.zeros(X.shape[1]); b[3] = 1
    for _ in range(15):
        l = np.exp(np.clip(X @ b, -4, 2.5)); s = np.linalg.solve((X * (w * l)[:, None]).T @ X + np.diag(pen), X.T @ (w * (y - l)) - pen * b); b += s
        if np.abs(s).max() < 1e-6: break
    return b


def losses(d, groups, trees=None):
    """Log loss of every test game. groups = [(columns, ridge)]; trees = columns for boosted trees on top."""
    y, w = d.scored.to_numpy(float), np.where(d.europe > 0, C.EURO_W, 1.0); h, a, o = C.pairs(d); year = d.year.to_numpy(); out = np.full(len(h), np.nan); ix = np.arange(len(h))
    loss = lambda e, k: -np.log(mt.wdl(*np.exp(C.widen(e[h], e[a], k)), C.RHO)[ix, o]); cols = [c for g, _ in groups for c in g]
    for t in YEARS:
        tr, seen, now = year < t, year[h] < t, year[h] == t; X = np.c_[np.ones(len(d)), d.europe, d.venue, d.eta]
        if cols: X = np.c_[X, (d[cols] - d.loc[tr, cols].mean()) / d.loc[tr, cols].std()]
        e = X @ poisson(X[tr], y[tr], w[tr], np.r_[np.full(4, 1e-6), *[np.full(len(g), float(r)) for g, r in groups]])
        k = C.minimize_scalar(lambda k: (w[h] * loss(e, k))[seen].sum(), bounds=(.7, 1.4), method="bounded", options=dict(xatol=.01)).x
        if trees:
            m = lgb.train(dict(objective="poisson", learning_rate=.03, num_leaves=4, min_data_in_leaf=600, feature_fraction=.3, bagging_fraction=.7, bagging_freq=1, lambda_l2=50, verbosity=-1, num_threads=4, seed=1),
                          lgb.Dataset(d.loc[tr, trees], y[tr], init_score=e[tr], weight=w[tr]), 200); e = e + m.predict(d[trees], raw_score=True)
        out[now] = loss(e, k)[now]
    return out, h


def versus_draft(rows=False):
    """The 25 December draft (goal ratings + boosted trees) on the same European games."""
    n = pd.read_csv(OUT / "past_european_games.csv", parse_dates=["date"]); o = blend.load(); cols = ["bayes", "gbm"]; o = o[o.season >= 2022].reset_index(drop=True); P = np.zeros((len(o), 3)); full = blend.load()
    for s in o.season.unique(): m = (o.season == s).to_numpy(); P[m] = mt.wdl(*(np.exp(z) for z in blend.apply(o[m], cols, blend.fit(full[full.season < s], cols))), -.015)
    o[["old_win", "old_draw", "old_loss"]] = P; parts = [n.assign(date=n.date + pd.Timedelta(days=k)).merge(o[["date", "home", "away", "old_win", "old_draw", "old_loss"]], on=["date", "home", "away"]) for k in (0, 1, -1)]
    j = pd.concat(parts, ignore_index=True); k = mt.outcome(j.home_goals.to_numpy(), j.away_goals.to_numpy()); i = np.arange(len(j)); a, b = (-np.log(j[c].to_numpy()[i, k]) for c in (["old_win", "old_draw", "old_loss"], ["win", "draw", "loss"]))
    if rows: return j.assign(change=b - a)
    rows = [dict(games=lab, n=int(m.sum()), draft=a[m].mean(), rebuilt=b[m].mean(), change=(b - a)[m].mean(), error=(b - a)[m].std() / m.sum() ** .5) for lab, m in (("Europe", np.ones(len(j), bool)), ("UCL", (j.competition == "UCL").to_numpy()))]
    return pd.DataFrame(rows)


def main():
    v = versus_draft(); v.to_csv(OUT / "style_vs_draft.csv", index=False, float_format="%.5f"); print(v.round(4).to_string(index=False), flush=True)
    d, K = data(); ch = [f"log {k}" for k in C.CHANCES]; rest = [k for k in K if k not in C.CHANCES]; rest += [f"opp_{k}" for k in rest]; clash = [f"{a} x {b}" for a, b in CLASHES]; base = [(ch, C.RIDGE)]
    tests = {"Goal ratings only": ([],), "+ chances from the profiles": (base,), "+ the other 29 style numbers too": (base + [(rest, 3000)],), "+ style clashes too": (base + [(clash, 3000)],), "+ boosted trees on everything too": (base, K + [f"opp_{k}" for k in K])}
    L = {}
    for n, a in tests.items(): L[n], h = losses(d, *a)
    q = d.iloc[h]; ok = ~np.isnan(L["Goal ratings only"]); eu = (q.europe > 0).to_numpy(); ucl = (q.comp == "UCL").to_numpy(); rows = []
    for n, x in L.items():
        for lab, m in (("all", ok), ("Europe", ok & eu), ("UCL", ok & ucl)):
            g, c = (x - L["Goal ratings only"])[m], (x - L["+ chances from the profiles"])[m]
            rows.append(dict(model=n, games=lab, n=int(m.sum()), logloss=x[m].mean(), vs_goals=g.mean(), vs_goals_error=g.std() / m.sum() ** .5, vs_chances=c.mean(), vs_chances_error=c.std() / m.sum() ** .5))
    r = pd.DataFrame(rows); r.to_csv(OUT / "style_tests.csv", index=False, float_format="%.5f"); print(r.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
