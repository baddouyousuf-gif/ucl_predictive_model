"""
How much does it cost a club to be without its regulars? Learned from past games, tested on seasons it has not seen.

For every past game: take the eleven players with the most minutes up to then (recent games count more), find those who
did not play at all, and add up their shares of the minutes. 0 = all eleven played, 1 = one ever-present player missed.
That number then corrects the model's goals: weight `own` for the club's own missing men, `opponent` for the other side's.

It needs the player minutes of the style data (kept outside this folder), so it only runs when they are there.
Writes outputs/absence_effect.json (used by rounds.py) and outputs/absence_tests.csv.
"""
import json, os, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import chances, metrics as mt, profile_metrics, style_names, test_market, workbook
ROOT = Path(__file__).resolve().parent.parent; STYLE = Path(os.environ.get("STYLE_DATA", ROOT.parent / "UCL Style Data"))
FILE, HALF_LIFE, BURN_IN = ROOT / "outputs/absence_effect.json", 60, 200      # days, minutes


def missing():
    """One row per club and game: the share of minutes held by the usual eleven who did not play."""
    p = pd.read_parquet(STYLE / "player_match.parquet", columns=["match_id", "date", "team", "player_id", "minutes"])
    p["date"] = pd.to_datetime(p.date); p["minutes"] = p.minutes.clip(0, 95).fillna(0); out = []
    for team, d in p.sort_values(["team", "date", "match_id"]).groupby("team", sort=False):
        ids = {k: i for i, k in enumerate(d.player_id.unique())}; played = np.zeros(len(ids)); total, last = 0.0, None
        for (date, match), g in d.groupby(["date", "match_id"], sort=True):
            i = g.player_id.map(ids).to_numpy()
            if last is not None: f = .5 ** ((date - last).days / HALF_LIFE); played *= f; total *= f
            if total > BURN_IN:
                usual = np.argsort(-played)[:11]; out.append((match, team, played[np.setdiff1d(usual, i)].sum() / total))
            played[i] += g.minutes.to_numpy(); total += 90; last = date
    return pd.DataFrame(out, columns=["match_id", "team", "missing"])


def sides(d, p):
    """The model's log goals for every row of d, and how many more regulars than usual each side was missing."""
    lh, la, h = chances.rates(p, d); h, a, _ = chances.pairs(d); e = np.empty(len(d)); e[h], e[a] = lh, la
    opp = np.empty(len(d)); m = d.missing.to_numpy(); opp[h], opp[a] = m[a], m[h]; return e, np.c_[m, opp]


def learn(d, p):
    """Two weights by Poisson regression on top of the model's own goals."""
    e, X = sides(d, p); y = d.scored.to_numpy(float); w = np.where(d.europe > 0, chances.EURO_W, 1.0); b = np.zeros(2)
    for _ in range(20): l = np.exp(e + X @ b); b += np.linalg.solve((X * (w * l)[:, None]).T @ X + 100 * np.eye(2), X.T @ (w * (y - l)) - 100 * b)
    return b


def test(d):
    rows = []
    for y in range(2022, 2027):
        p = chances.fit(d[d.year < y]); b = learn(d[d.year < y].reset_index(drop=True), p); x = d[d.year == y].reset_index(drop=True)
        e, X = sides(x, p); h, a, o = chances.pairs(x); q = x.iloc[h][["match_id", "date", "comp", "year", "europe"]].copy(); i = np.arange(len(h))
        for k, v in (("without", e), ("with", e + X @ b)): q[k] = -np.log(mt.wdl(np.exp(v[h]), np.exp(v[a]), chances.RHO)[i, o])
        rows.append(q)
    return pd.concat(rows, ignore_index=True)


def main():
    if not (STYLE / "player_match.parquet").exists(): print("absences: no player minutes here, keeping the last weights"); return
    d = chances.table(); g = profile_metrics.games(workbook.table("chances_by_game")); m = missing(); names = style_names.link(g, workbook.matches())
    m["team"] = m.team.map(names).fillna(m.team); d = d.merge(m.drop_duplicates(["match_id", "team"]), on=["match_id", "team"], how="left"); usual = d.missing.mean()
    d["missing"] = (d.missing - usual).fillna(0); q = test(d); week = test_market.week(q.date); out = []
    for name, k in (("all games", q.year > 0), ("European games", q.europe > 0), ("Champions League", q.comp == "UCL"), ("Champions League, autumn 2026", (q.comp == "UCL") & (q.year == 2026))):
        r = test_market.redraw((q["with"] - q.without)[k].to_numpy(), week[k.to_numpy()]); out.append(dict(games_in=name, games=int(k.sum()), model=q.without[k].mean(), with_missing_regulars=q["with"][k].mean(), change=r["change"], low=r["low"], high=r["high"]))
    if test_market.ODDS.exists():       # the same league games as in test_market.py, next to the bookmakers
        z = test_market.leagues().drop_duplicates("match_id"); k = 1 / z[["OddHome", "OddDraw", "OddAway"]].to_numpy(); k /= k.sum(1, keepdims=True)
        z["bookmakers"] = test_market.loss(k, mt.outcome(z.home_goals.to_numpy(), z.away_goals.to_numpy())); z = q.merge(z[["match_id", "bookmakers"]], on="match_id"); r = test_market.redraw(z["with"] - z.without, test_market.week(z.date))
        out.append(dict(games_in="League games with odds, 2022-26", games=len(z), model=z.without.mean(), with_missing_regulars=z["with"].mean(), change=r["change"], low=r["low"], high=r["high"], bookmakers=z.bookmakers.mean()))
    out = pd.DataFrame(out); out.to_csv(ROOT / "outputs/absence_tests.csv", index=False, float_format="%.5f"); print(out.round(4).to_string(index=False))
    p = chances.fit(d[d.year < 2026]); b = learn(d[d.year < 2026].reset_index(drop=True), p)
    json.dump(dict(own=round(float(b[0]), 4), opponent=round(float(b[1]), 4), usual=round(float(usual), 3), learned_on="games of August 2021 to June 2026"), open(FILE, "w"), indent=1); print(open(FILE).read())


if __name__ == "__main__": main()
