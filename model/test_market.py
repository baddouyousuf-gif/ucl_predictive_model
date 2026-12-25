"""
Test: how much of the published forecast should be the bookmakers?

No free source has past Champions League odds, so the share is tested on league games of 2022-23 to 2025-26, where both are known.
Error ranges come from redrawing whole weeks of games, because games of the same week are not independent.
Writes outputs/market_tests.csv and outputs/gains.csv.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import minimize_scalar
sys.path.insert(0, str(Path(__file__).parent))
import chances as C, metrics as mt, style_names, workbook as W
OUT = C.ROOT / "outputs"; ODDS = C.ROOT / "raw/xgabora/club-football-match-data-2000-2025/data/Matches.csv"


def redraw(gain, week, n=5000):
    """Average gain and the range that holds 95% of the averages when weeks are drawn again."""
    g = pd.DataFrame(dict(g=np.asarray(gain), w=np.asarray(week))).groupby("w").g.agg(["sum", "size"]).to_numpy(); i = np.random.default_rng(1).integers(0, len(g), (n, len(g)))
    x = g[i, 0].sum(1) / g[i, 1].sum(1); return dict(games=int(g[:, 1].sum()), blocks=len(g), change=g[:, 0].sum() / g[:, 1].sum(), low=np.quantile(x, .025), high=np.quantile(x, .975))


def mix(p, q, k): x = p ** (1 - k) * q ** k; return x / x.sum(1, keepdims=True)
def loss(p, o): return -np.log(p[np.arange(len(o)), o])
def week(d): return pd.to_datetime(d).dt.to_period("W-MON").astype(str)


def leagues():
    q = C.past(C.table()); q = q[q.europe == 0]
    m = pd.read_csv(ODDS, low_memory=False, usecols=["Division", "MatchDate", "HomeTeam", "AwayTeam", "FTHome", "FTAway", "OddHome", "OddDraw", "OddAway"]).dropna(); m["date"] = pd.to_datetime(m.MatchDate); m = m[m.date >= q.date.min()]
    m = m[m.Division.isin(["E0", "SP1", "D1", "I1", "F1", "N1", "B1", "P1", "T1", "G1"])]; g = pd.DataFrame(dict(date=m.date, team=m.HomeTeam, opp=m.AwayTeam, goals=m.FTHome.astype(int), goals_against=m.FTAway.astype(int), venue=.5))
    name = style_names.link(g, W.matches()); m["home"], m["away"] = m.HomeTeam.map(name), m.AwayTeam.map(name)
    return q.merge(m[["date", "home", "away", "OddHome", "OddDraw", "OddAway"]], on=["date", "home", "away"])


def main():
    d = leagues(); p = d[["win", "draw", "loss"]].to_numpy(); q = 1 / d[["OddHome", "OddDraw", "OddAway"]].to_numpy(); q /= q.sum(1, keepdims=True); o = mt.outcome(d.home_goals.to_numpy(), d.away_goals.to_numpy()); rows = []
    best = lambda m: float(minimize_scalar(lambda k: loss(mix(p, q, k), o)[m].mean(), bounds=(0, 1.3), method="bounded").x)
    for s in [*sorted(d.season.unique()), "all"]:
        m = np.ones(len(d), bool) if s == "all" else (d.season == s).to_numpy(); rows.append(dict(season=s, games=int(m.sum()), model=loss(p, o)[m].mean(), half=loss(mix(p, q, .5), o)[m].mean(), market=loss(q, o)[m].mean(), best_share=best(m)))
    r = pd.DataFrame(rows); r.to_csv(OUT / "market_tests.csv", index=False, float_format="%.5f"); print(r.round(4).to_string(index=False)); g = []
    w = week(d.date); g.append(dict(test="Model against bookmakers", games_in="10 leagues, 2022-26", **redraw(loss(p, o) - loss(q, o), w))); g.append(dict(test="Half and half against bookmakers", games_in="10 leagues, 2022-26", **redraw(loss(mix(p, q, .5), o) - loss(q, o), w)))
    import test_style as T
    x, _ = T.data(); base = [([f"log {k}" for k in C.CHANCES], C.RIDGE)]; a, h = T.losses(x, []); b, _ = T.losses(x, base); y = x.iloc[h]; ok = ~np.isnan(a)
    for n, m in (("all", ok), ("Europe", ok & (y.europe > 0).to_numpy()), ("Champions League", ok & (y.comp == "UCL").to_numpy()), ("Leagues", ok & (y.europe == 0).to_numpy())): g.append(dict(test="Chances from the profiles added to the goal ratings", games_in=n, **redraw((b - a)[m], week(y.date)[m])))
    v = T.versus_draft(rows=True); g.append(dict(test="Rebuilt model against the 25 December draft", games_in="Europe, 2022-26", **redraw(v.change, week(v.date))))
    t = pd.read_csv(OUT / "tracking.csv"); t = t[(t.venue == "H") & t.points.notna()]; z = mt.outcome(t.gf.to_numpy(), t.ga.to_numpy()); f = lambda n: loss(t[[f"{n}_win", f"{n}_draw", f"{n}_loss"]].to_numpy(), z)
    for n, k in (("Model", "model"), ("Published forecast", "blend")): g.append(dict(test=f"{n} against bookmakers", games_in="Champions League this season", **redraw(f(k) - f("market"), t.matchday)))
    g = pd.DataFrame(g); g.to_csv(OUT / "gains.csv", index=False, float_format="%.5f"); print(g.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
