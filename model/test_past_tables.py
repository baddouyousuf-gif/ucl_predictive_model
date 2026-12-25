"""Test: stand after matchday 6 of 2024-25 and 2025-26, forecast the final table, compare with what happened."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import chances as C, engine as E, style_history, simulate as S
ROOT = E.ROOT

def one(season):
    h = E.history(); # weights from earlier seasons only
    p = C.fit(PAST[PAST.year < season])
    L = h[(h.comp == "UCL") & (h.date >= f"{season}-09-10") & (h.date <= f"{season+1}-01-31")].sort_values("date").reset_index(drop=True)
    assert len(L) == 144
    played, left = L.iloc[:108], L.iloc[108:]; asof = left.date.min()
    fx = E.as_fixtures(left, h); lh, la, R, _ = E.predict(h, G, asof, fx, p)
    teams = sorted(set(L.home)); n = 40000; dh, da = E.draws(R, teams, fx, n)
    league = S.League(teams, played, left); actual = S.League(teams, L, L.iloc[:0]).table()[0][0]
    now = league.table(final=False)[0][0]
    pos, t, *_ = S.run(league, np.exp(lh + dh), np.exp(la + da), C.RHO)
    s = pd.DataFrame(dict(season=season, team=teams, now=now, actual=actual, exp_pos=pos.mean(0), top8=(pos <= 8).mean(0), top24=(pos <= 24).mean(0),
                          lo=np.quantile(pos, .1, 0), hi=np.quantile(pos, .9, 0)))
    s["p_exact"] = [(pos[:, i] == actual[i]).mean() for i in range(36)]
    # coin-flip simulation: every remaining game an average game, no team knowledge
    p0, *_ = S.run(league, np.full((n, 36), 1.65), np.full((n, 36), 1.3), C.RHO)
    s["top8_flat"], s["top24_flat"] = (p0 <= 8).mean(0), (p0 <= 24).mean(0)
    return s

if __name__ == "__main__":
    PAST, G = C.table(), style_history.games()
    r = pd.concat([one(2024), one(2025)])
    r.to_csv(ROOT / "outputs/backtest_final_tables.csv", index=False)
    for s, g in list(r.groupby("season")) + [("both", r)]:
        a8, a24 = g.actual <= 8, g.actual <= 24; k = 2 if s == "both" else 1
        pick = lambda c, m: g.groupby("season")[c].rank(ascending=False, method="first") <= m
        print(s, "top8 right", (pick("top8", 8) & a8).sum(), "of", 8 * k, "| table-as-it-stands", ((g.now <= 8) & a8).sum(),
              "| top24 right", (pick("top24", 24) & a24).sum(), "of", 24 * k, "| stands", ((g.now <= 24) & a24).sum(),
              "| Brier top8 %.4f flat %.4f stands %.4f" % tuple(((x - a8) ** 2).mean() for x in (g.top8, g.top8_flat, (g.now <= 8) * 1.)),
              "| top24 %.4f flat %.4f stands %.4f" % tuple(((x - a24) ** 2).mean() for x in (g.top24, g.top24_flat, (g.now <= 24) * 1.)),
              "| in 80%% range %.2f | mean abs pos err %.2f stands %.2f" % (((g.actual >= g.lo) & (g.actual <= g.hi)).mean(), (g.exp_pos - g.actual).abs().mean(), (g.now - g.actual).abs().mean()))
