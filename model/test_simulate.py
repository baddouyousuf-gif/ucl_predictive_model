"""Checks: the simulator must reproduce real final tables, the current official table, and known probabilities."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import simulate as S, metrics as mt, workbook as W

FINAL_2425 = ("Liverpool|Barcelona|Arsenal|Inter|Atlético|Leverkusen|Lille|Aston Villa|Atalanta|Dortmund|Real Madrid|Bayern|Milan|PSV|"
              "PSG|Benfica|Monaco|Brest|Feyenoord|Juventus|Celtic|Manchester City|Sporting|Club Brugge|Dinamo Zagreb|Stuttgart|"
              "Shakhtar|Bologna|Crvena|Sturm|Sparta|Leipzig|Girona|Salzburg|Slovan|Young Boys").split("|")

def league_phase(season):
    d = W.matches()
    d = d[(d.comp == "UCL") & (d.date >= f"{season}-09-10") & (d.date <= f"{season+1}-01-31")]
    assert len(d) == 144, len(d)
    return d.sort_values("date").reset_index(drop=True)

def test_past():
    d = league_phase(2024); teams = sorted(set(d.home))
    L = S.League(teams, d, d.iloc[:0]); pos, _ = L.table()
    got = [teams[i] for i in np.argsort(pos[0])]
    for i, (g, e) in enumerate(zip(got, FINAL_2425), 1):
        assert e in g, (i, g, e)
    # playing the last 36 games "in simulation" with the true scores must give the same table
    L2 = S.League(teams, d.iloc[:108], d.iloc[108:]); l = d.iloc[108:]
    p2, _ = L2.table(l.hg.to_numpy()[None], l.ag.to_numpy()[None]); assert (p2 == pos).all()

def test_current():
    r = W.table("ucl_results").rename(columns=dict(home_goals="hg", away_goals="ag"))
    s = W.table("ucl_standings"); f = W.table("ucl_fixtures")
    L = S.League(sorted(s.team), r, f); pos, t = L.table(final=False)
    for _, x in s.iterrows():
        i = L.ix[x.team]; assert (t["pts"][0, i], t["gd"][0, i], t["gf"][0, i]) == (x.pts, x.gd, x.gf), x.team
        assert pos[0, i] == x.pos, (x.team, pos[0, i], x.pos)
    assert (L.opp.sum(1) == 8).all() and L.opp.max() == 1

def test_sampler():
    lh, la = np.full((400000, 1), 1.6), np.full((400000, 1), 1.1)
    x, y = S.sample_scores(lh, la, -0.08, np.random.default_rng(0))
    p = mt.wdl([1.6], [1.1], -0.08)[0]; e = [(x > y).mean(), (x == y).mean(), (x < y).mean()]
    assert np.abs(p - e).max() < 0.004, (p, e)

if __name__ == "__main__":
    for f in (test_past, test_current, test_sampler): f(); print("ok", f.__name__)
