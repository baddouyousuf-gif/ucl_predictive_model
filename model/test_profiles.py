"""Do the profile numbers say anything about games they have not seen?

Usage: python model/test_profiles.py [--half-lives]
For the Champions League main rounds of the last three autumns, every number is predicted from games before a cut-off date
and compared with what then happened. Writes outputs/profiles/metric_tests.csv:
  link      correlation between expected and actual, 0 = no use, 1 = perfect. Single games are noisy, so .3 is already useful
  miss      typical miss of the fair number;  miss_plain: of the club's own plain average over the last 100 days
--half-lives compares how fast old games should fade, on eight numbers.
"""
import argparse, os, sys
from multiprocessing import get_context
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import profile_metrics as PM, profile_ratings as R, workbook as W

ROUNDS = [(f"{y}-{a}", f"{y}-{b}") for y in (2024, 2025, 2026) for a, b in (("09-07", "10-10"), ("10-10", "11-15"), ("11-15", "12-31"))]


def job(a):
    key, hl = a; m = next(x for x in PM.METRICS if x.key == key); start, out = None, []
    for lo, hi in ROUNDS:
        lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); te = PM.observed(G[(G.comp == R.UCL) & (G.date >= lo) & (G.date < hi)], m, hi, 1e6); d = PM.observed(G, m, lo, hl)
        f = R.Fit(d, m.zero_sum, rounds=8 if start else 30, start=start); start = (f.var, f.ve); te = te[te.team.isin(f.league.index) & te.opp.isin(f.league.index)]
        v, _ = f.value(np.array([f.row(r.team, r.opp, venue=r.venue, comp=R.UCL) for r in te.itertuples()])); r = d[d.date > lo - pd.Timedelta(days=100)]; raw = (r.y * r.raw_w).groupby(r.team).sum() / r.groupby("team").raw_w.sum()
        out.append(pd.DataFrame(dict(y=te.y.to_numpy(), w=te.raw_w.to_numpy(), fair=v, plain=te.team.map(raw).to_numpy())))
    o = pd.concat(out).dropna(); miss = lambda c: np.sqrt(np.average((o.y - o[c]) ** 2, weights=o.w)); c = np.cov(o.y, o.fair, aweights=o.w)
    return dict(key=key, metric=m.name, half_life=hl, team_games=len(o), link=c[0, 1] / np.sqrt(c[0, 0] * c[1, 1]), miss=miss("fair"), miss_plain=miss("plain"))


def main():
    global G
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--half-lives", action="store_true"); a = ap.parse_args(); G = PM.games()
    todo = [(k, h) for k in ("possession", "npxg", "speed", "pressing", "crosses", "counter_xg", "high_wins", "ball_win_height") for h in (60, 120, 240, 480)] if a.half_lives else [(m.key, PM.HALF_LIFE) for m in PM.METRICS]
    with get_context("fork").Pool(min(4, os.cpu_count())) as p: d = pd.DataFrame(p.map(job, todo, chunksize=1))
    if a.half_lives: print((d.pivot(index="key", columns="half_life", values="miss")).round(3).to_string()); return
    d = d.drop(columns="half_life").sort_values("link", ascending=False).round(4); out = W.ROOT / "outputs/profiles"; out.mkdir(parents=True, exist_ok=True); d.to_csv(out / "metric_tests.csv", index=False); print(d.drop(columns="metric").to_string(index=False))


if __name__ == "__main__":
    main()
