"""Team profiles for the 36 clubs, as they stood before each matchday, and what two profiles say about a game.

Usage: python model/profiles.py [--workers 4]
Writes pipeline/downloads/, from where to_excel.py puts them in the workbook:
  team_profiles.csv    club x metric x matchday: the fair number, its error, rank among the 36, raw average, games
  team_summary.csv     one row per club: formation, coach, star, one line on how it plays
  team_heatmap.csv     share of touches and of defensive actions in each of 120 zones
  team_positions.csv   average place on the pitch of each regular player
  matchup_games.csv    all 144 league phase games: what each side is expected to do, using only what was known beforehand
And outputs/profiles/matchup_pairs.csv: any two clubs, home and away, on today's profiles.
"""
import argparse, itertools, os, sys
from multiprocessing import get_context
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import profile_metrics as PM, profile_ratings as R, profile_squad as P, workbook as W

OUT, PAIRS = W.ROOT / "pipeline/downloads", W.ROOT / "outputs/profiles"
# How a club that is unusually high or low on a number is described.
SAY = {"possession": ("keep the ball", "let the other side have the ball"), "speed": ("go forward fast", "build slowly"), "long_balls": ("play long", "play short"), "pressing": ("press hard", "sit off instead of pressing"),
       "ball_win_height": ("win the ball high", "win the ball deep"), "crosses": ("cross a lot", "rarely cross"), "centre": ("attack through the middle", "attack down the sides"), "left": ("lean to the left", None), "right": ("lean to the right", None),
       "counter_xg": ("are dangerous on the counter", None), "set_piece_xg": ("get a lot from set pieces", "get little from set pieces"), "passes_before_goal": ("score after long passing moves", "score after few passes"),
       "take_ons": ("dribble a lot", "rarely dribble"), "offsides_won": ("catch opponents offside", None)}


def schedule():
    f = pd.concat([W.table("ucl_results"), W.table("ucl_fixtures")])[["matchday", "date", "home", "away"]]
    return f.astype({"matchday": int}).sort_values(["matchday", "date", "home"]).reset_index(drop=True)


def weighted(d, by): return (d.y * d.raw_w).groupby(d[by]).sum() / d.groupby(by).raw_w.sum()


def one_metric(key):
    """A metric before every matchday. The spread between clubs learned for one matchday is the starting point for the next."""
    m = next(x for x in PM.METRICS if x.key == key); start, prof, games, pairs = None, [], [], None
    for md, cut in CUTS:
        d = PM.observed(G, m, cut); f = R.Fit(d, m.zero_sum, rounds=8 if start else 30, start=start); start = (f.var, f.ve); last = md == CUTS[-1][0]
        known = [t for t in TEAMS if t in f.league.index]; p = R.profile(f, known); s = d[d.season.isin(PM.THIS_SEASON)]; seen = s[s.team.isin(TEAMS)]; n, eu = seen.groupby("team").size(), seen[seen.europe == 1].groupby("team").size()
        for side, name, good in (("for", m.name, m.good), ("against", m.against, m.good_against)):
            if name: prof.append(pd.DataFrame(dict(matchday=md, team=p.team, group=PM.DEF if side == "against" and m.group == PM.CHANCE else m.group, metric=name, key=f"{key}_{side}", value=p[side], error=p[side + "_se"], raw_average=p.team.map(weighted(s, "team" if side == "for" else "opp")),
                                                   unit=m.unit, higher_is_better=good, games=p.team.map(n).fillna(0).astype(int), european_games=p.team.map(eu).fillna(0).astype(int))))
        if key == "npxg": sw = P.swing(f, d, set(TEAMS)); prof.append(tidy(sw, md, seen))
        def meet(x): return f.value(np.array([f.row(a, b, venue=v, comp=R.UCL) for a, b, v in x]))
        fx = SCHED[(SCHED.matchday >= md) if last else SCHED.matchday == md]; fx = fx[fx.home.isin(known) & fx.away.isin(known)]
        (h, he), (w, we) = meet([(x.home, x.away, .5) for x in fx.itertuples()]), meet([(x.away, x.home, -.5) for x in fx.itertuples()])
        games.append(fx.assign(key=key, metric=m.name, unit=m.unit, home_expected=h, away_expected=w, home_error=he, away_error=we, game_spread=f.noise()))
        if last:
            pr = list(itertools.permutations(known, 2)); pairs = pd.DataFrame(pr, columns=["home", "away"]).assign(key=key, metric=m.name, unit=m.unit, home_expected=meet([(x, y, .5) for x, y in pr])[0], away_expected=meet([(y, x, -.5) for x, y in pr])[0])
    return pd.concat(prof), pd.concat(games), pairs


def tidy(d, md, seen):
    n, eu = seen.groupby("team").size(), seen[seen.europe == 1].groupby("team").size(); g = d.key.map(P.NAMES); d = d.assign(matchday=md, group=g.str[0], metric=g.str[1], unit=g.str[2], higher_is_better=g.str[3])
    return d.assign(games=d.team.map(n).fillna(0).astype(int), european_games=d.team.map(eu).fillna(0).astype(int))


def people():
    p = P.players(); s = G[G.season.isin(PM.THIS_SEASON) & G.team.isin(TEAMS) & G.passes.notna()]; rows, extra = [], None
    for md, cut in CUTS:
        c = pd.Timestamp("2100-01-01") if cut is None else cut; a, b = p[p.date < c], s[s.date < c]; st, extra = P.stability(a, b, c); thin = [t for t, n in b.groupby("team").size().items() if n < 12]
        rows += [tidy(P.reliance(a, P.season_totals(thin) if cut is None else None), md, b), tidy(st, md, b)]
    return pd.concat(rows), extra, P.positions(p)


def line(x):
    """Up to four things that set a club apart: in the outer fifth of the 36, and further from the average than chance explains."""
    out = []
    for r in x[x.key.str.endswith("_for")].itertuples():
        say = SAY.get(r.key[:-4])
        if say and r.percentile == r.percentile:
            far = r.percentile - 50; w = say[0] if far > 0 else say[1]
            if w and abs(far) >= 30 and abs(r.value - MEAN[r.key]) > 1.5 * r.error: out.append((abs(far), w))
    out = [w for _, w in sorted(out, reverse=True)[:4]]
    return ("They " + (", ".join(out[:-1]) + " and " + out[-1] if len(out) > 1 else out[0]) + ".") if out else "Close to the average club on most things."


def main():
    global G, TEAMS, SCHED, CUTS, MEAN
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--workers", type=int, default=min(4, os.cpu_count())); a = ap.parse_args()
    G = PM.games(); TEAMS = sorted(W.table("teams").team); SCHED = schedule(); PAIRS.mkdir(parents=True, exist_ok=True)
    first = SCHED.groupby("matchday").date.min(); played = int(W.table("ucl_results").matchday.max()); CUTS = [(md, pd.Timestamp(first[md])) for md in range(1, played + 1)] + [(played + 1, None)]      # None: everything known today
    with get_context("fork").Pool(a.workers) as pool: ppl = pool.apply_async(people); ht = pool.apply_async(P.heat); res = pool.map(one_metric, [m.key for m in PM.METRICS], chunksize=1); ppl, ht = ppl.get(), ht.get()
    prof = pd.concat([r[0] for r in res] + [ppl[0]], ignore_index=True); rank = prof.groupby(["matchday", "key"]).value.rank(method="average"); size = prof.groupby(["matchday", "key"]).value.transform("count"); prof["percentile"] = 100 * (rank - 1) / (size - 1)
    prof["as_of"] = prof.matchday.map({md: (str(c)[:10] if c is not None else str(G.date.max())[:10]) for md, c in CUTS}); prof["few_games"] = (prof.games < 12).astype(int)
    t = PAIRS / "metric_tests.csv"; link = pd.read_csv(t).set_index("key").link if t.exists() else pd.Series(dtype=float)            # written by test_profiles.py
    link = prof.key.str.replace("_(for|against)$", "", regex=True).map(link); prof["predicts_next_game"] = np.select([link >= .5, link >= .3, link.notna()], ["well", "somewhat", "weakly"], "not tested")
    cols = "matchday as_of team group metric key value error percentile raw_average star unit higher_is_better games european_games few_games predicts_next_game".split()
    prof = prof[cols].sort_values(["matchday", "team", "group", "key"]); now = prof[prof.matchday == CUTS[-1][0]]; star = now[now.key == "star_goals"].set_index("team"); main_man = now[now.key == "star_chances"].set_index("team")
    MEAN = now.groupby("key").value.mean()
    summ = pd.DataFrame([dict(team=t, **ppl[1].get(t, {}), top_scorer=star.star.get(t), top_scorer_share_of_goals=star.raw_average.get(t), main_man=main_man.star.get(t), main_man_share_of_chances=main_man.value.get(t),
                              how_they_play=line(now[now.team == t]), games=star.games.get(t), as_of=now.as_of.iloc[0]) for t in TEAMS])
    for name, d in (("team_profiles", prof), ("team_summary", summ), ("team_heatmap", ht.round(5)), ("team_positions", ppl[2]), ("matchup_games", pd.concat([r[1] for r in res], ignore_index=True))): d.round(5 if "heat" in name else 3).to_csv(OUT / f"{name}.csv", index=False); print(name, d.shape)
    pd.concat([r[2] for r in res], ignore_index=True).round(3).to_csv(PAIRS / "matchup_pairs.csv", index=False)


if __name__ == "__main__":
    main()
