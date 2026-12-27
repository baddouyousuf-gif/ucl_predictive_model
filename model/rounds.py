"""
Step 6. Forecast each matchday, freeze it, and score it once it has been played.

Run it before a round and after it:  python model/rounds.py [--asof YYYY-MM-DD]

  matchdays already played with no saved forecast   replayed, using only games from before the matchday began
  the next matchday                                 live forecast, rewritten freely until the round starts
  a live matchday that has started                  never rewritten

Three versions of every forecast:
  model    goal ratings + chance creation from the team profiles (+ known absences when live). No betting data.
  market   goal rates behind the DraftKings prices; games without prices use market-implied team ratings
  blend    between the two, halfway unless market_share in the Settings sheet says otherwise. This is the published one.

Saved in outputs/predictions/: matchday_NN_matches.csv, matchday_NN_table.csv (after that matchday, if every pick
comes true: whole points and goals), matchday_NN_average.csv (after that matchday, averages of the simulations),
matchday_NN_final.csv (after matchday 8), matchday_NN_places.csv (chance of every final place), matchday_NN.json
Scores in outputs/: tracking.csv, oos_this_season_scores.csv, oos_this_season_matches.csv
"""
import argparse, datetime as dt, json, shutil, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import blend, chances, engine as E, features, inputs as I, metrics as mt, simulate as S, style_history, workbook
ROOT = E.ROOT; PRED = ROOT / "outputs/predictions"; START = pd.Timestamp("2026-09-01"); V = ("model", "market", "blend")
SET = workbook.settings()


def schedule():
    r = workbook.table("ucl_results").rename(columns=dict(home_goals="hg", away_goals="ag"))
    s = pd.concat([r, workbook.table("ucl_fixtures")]).drop_duplicates(["home", "away"]).sort_values(["matchday", "date", "home"])
    assert len(s) == 144 and (s.groupby("matchday").size() == 18).all()
    return s.reset_index(drop=True)


def place_table(teams, pos, t, md):
    """Average simulated table, in the layout of the real one."""
    d = pd.DataFrame(dict(club=teams, mp=md, w=t["w"].mean(0), gf=t["gf"].mean(0), gd=t["gd"].mean(0), pts=t["pts"].mean(0), avg_place=pos.mean(0),
                          place_low=np.quantile(pos, .1, 0), place_high=np.quantile(pos, .9, 0), best=pos.min(0), worst=pos.max(0), top8=(pos <= 8).mean(0), top24=(pos <= 24).mean(0)))
    d["d"] = d.pts - 3 * d.w; d["l"] = md - d.w - d.d; d["ga"] = d.gf - d.gd
    d = d.sort_values(["avg_place", "club"]).reset_index(drop=True); d.insert(0, "place", range(1, len(d) + 1))
    return d[["place", "club", "mp", "w", "d", "l", "gf", "ga", "gd", "pts", "avg_place", "place_low", "place_high", "best", "worst", "top8", "top24"]]


def picks(m, rho):
    """My pick for each game: the likeliest result, with its likeliest score. The likeliest result is almost never a draw."""
    M = mt.grid(m.blend_home_goals.to_numpy(), m.blend_away_goals.to_numpy(), rho); i, j = np.indices(M.shape[1:]); res = np.where(i > j, 0, np.where(i == j, 1, 2))
    best = m[["blend_home", "blend_draw", "blend_away"]].to_numpy().argmax(1); at = np.where(res[None] == best[:, None, None], M, -1).reshape(len(m), -1).argmax(1); return at // M.shape[2], at % M.shape[2]


def pick_table(sch, md, m, average):
    """The table a reader would see if every pick for matchday md came true: real points so far plus 3, 1 or 0, and whole goals."""
    teams = sorted(set(sch.home)); before, now = sch[sch.matchday < md], m[m.matchday == md].rename(columns=dict(pick_home_goals="hg", pick_away_goals="ag")); up = pd.concat([before[["home", "away", "hg", "ag"]], now[["home", "away", "hg", "ag"]]])
    coef = workbook.table("teams").set_index("team").uefa_coefficient.reindex(teams); disc = pd.Series(0.0, teams).add(before.groupby("home").home_disciplinary.sum(), fill_value=0).add(before.groupby("away").away_disciplinary.sum(), fill_value=0).reindex(teams)
    pos, t = S.League(teams, up, up.iloc[:0], coef, disc).table(final=md == 8); d = pd.DataFrame(dict(place=pos[0], club=teams, mp=md, w=t["w"][0], gf=t["gf"][0], gd=t["gd"][0], pts=t["pts"][0]))
    d["d"] = d.pts - 3 * d.w; d["l"] = md - d.w - d.d; d["ga"] = d.gf - d.gd; n = ["place", "mp", "w", "d", "l", "gf", "ga", "gd", "pts"]; d[n] = d[n].astype(int)
    return d.merge(average[["club", "place_low", "place_high", "top8", "top24"]], on="club").sort_values("place")[["place", "club", *n[1:], "place_low", "place_high", "top8", "top24"]]


def simulate(sch, md, rates, noise, rho, sims):
    """Play matchday md onward. Returns the table after md and after matchday 8, for one set of goal rates."""
    teams = sorted(set(sch.home)); before, left = sch[sch.matchday < md], sch[sch.matchday >= md]
    coef = workbook.table("teams").set_index("team").uefa_coefficient.reindex(teams)
    disc = pd.Series(0.0, teams).add(before.groupby("home").home_disciplinary.sum(), fill_value=0).add(before.groupby("away").away_disciplinary.sum(), fill_value=0).reindex(teams)
    rng = np.random.default_rng(100 + md); lh, la = np.exp(rates[0] + noise[0]), np.exp(rates[1] + noise[1])
    hg, ag = S.sample_scores(lh, la, rho, rng); k = (left.matchday == md).to_numpy()
    L8 = S.League(teams, before, left, coef, disc); p8, t8 = L8.table(hg, ag, rng)
    if md == 8: return teams, p8, t8, p8, t8, hg, ag
    L = S.League(teams, before, left[k]); p, t = L.table(hg[:, k], ag[:, k], final=False)
    return teams, p, t, p8, t8, hg, ag


def forecast(md, kind, sch, h, g, asof, weights, sims):
    """One forecast made on day `asof`, before matchday md, for every game from md to the end."""
    id_, rho = E.ids(), chances.RHO; left = sch[sch.matchday >= md]; names = sorted(set(sch.home))
    fx = E.as_fixtures(pd.DataFrame(dict(date=left.date, home=left.home.map(id_), away=left.away.map(id_))), h, 10_000_000 + 1000 * md)
    x, y, R, side = E.predict(h, g, asof, fx, weights)
    T = R.table().reindex([id_[t] for t in names]); ATT, DFN = T.att.to_numpy(), T.dfn.to_numpy()
    if kind == "live":
        miss = I.absences(names); w = json.load(open(ROOT / "outputs/absence_effect.json")); a, b = (np.array([miss.loc[t, m] for t, m in zip(left[k], left.matchday)]) for k in ("home", "away"))
        x, y = x + w["own"] * a + w["opponent"] * b, y + w["own"] * b + w["opponent"] * a
    rates = dict(model=(x, y)); o = workbook.table("ucl_match_odds_draftkings"); o = o[o.matchday <= (8 if kind == "live" else md)].reset_index(drop=True)
    has = set(zip(o[o.matchday >= md].home, o[o.matchday >= md].away))
    if len(o):
        lam, P = I.implied_rates(o, rho); mA, mD, mu, he = I.market_ratings(o, lam, ATT, DFN, names); ix = {t: i for i, t in enumerate(names)}
        i, j = left.home.map(ix).to_numpy(), left.away.map(ix).to_numpy(); u, v = mu + he / 2 + mA[i] - mD[j], mu - he / 2 + mA[j] - mD[i]
        look = {(r.home, r.away): l for r, l in zip(o.itertuples(), lam)}; q = {(r.home, r.away): z for r, z in zip(o.itertuples(), P)}
        for n, k in enumerate(zip(left.home, left.away)):
            if k in look: u[n], v[n] = look[k]
        rates["market"] = (u, v); k = SET["market_share"]; rates["blend"] = ((1 - k) * x + k * u, (1 - k) * y + k * v)
    else: rates["blend"] = rates["model"]
    noise = E.draws(R, [id_[t] for t in names], fx, sims)
    m = left[["matchday", "date", "home", "away"]].reset_index(drop=True); out = {}
    for ver, r in rates.items():
        W = mt.wdl(np.exp(r[0]), np.exp(r[1]), rho); m[[f"{ver}_home_goals", f"{ver}_away_goals"]] = np.exp(np.c_[r])
        if ver == "market": W = np.array([q.get(k, w) for k, w in zip(zip(m.home, m.away), W)]); m["priced"] = [k in has for k in zip(m.home, m.away)]
        m[[f"{ver}_home", f"{ver}_draw", f"{ver}_away"]] = W
        teams, p1, t1, p8, t8, *_ = simulate(sch, md, r, noise, rho, sims)
        out[ver] = place_table(teams, p1, t1, md), place_table(teams, p8, t8, 8), pd.DataFrame({k: (p8 == k).mean(0) for k in range(1, 37)}, index=pd.Index(teams, name="club"))
    for k in ("home", "draw", "away"): m[f"our_odds_{k}"] = 1 / m[f"model_{k}"]
    for k, c in (("npxg", "xg"), ("shots", "shots"), ("box_touches", "box_touches"), ("big_chances", "big_chances")):       # profile against profile
        v = side[k].to_numpy(); n = len(m); m[f"profile_home_{c}"], m[f"profile_away_{c}"] = v[:n], v[n:]
    m = m.merge(o[["home", "away", "home_odds", "draw_odds", "away_odds"]].rename(columns=dict(home_odds="draftkings_home", draw_odds="draftkings_draw", away_odds="draftkings_away")), on=["home", "away"], how="left")
    PRED.mkdir(exist_ok=True, parents=True); b = PRED / f"matchday_{md:02d}"
    m["pick_home_goals"], m["pick_away_goals"] = picks(m, rho); m.to_csv(f"{b}_matches.csv", index=False, float_format="%.4f")
    pick_table(sch, md, m, out["blend"][0]).to_csv(f"{b}_table.csv", index=False, float_format="%.4f")
    for n, suffix in ((0, "average"), (1, "final")):
        pd.concat([v[n].assign(version=k) for k, v in out.items()]).to_csv(f"{b}_{suffix}.csv", index=False, float_format="%.4f")
    pd.concat([v[2].assign(version=k) for k, v in out.items()]).to_csv(f"{b}_places.csv", float_format="%.5f")
    json.dump(dict(matchday=md, kind=kind, data_until=str((pd.Timestamp(asof) - pd.Timedelta(days=1)).date()), first_game=str(left[left.matchday == md].date.min()), sims=sims), open(f"{b}.json", "w"), indent=1)
    print(f"matchday {md}: {kind}, data before {pd.Timestamp(asof).date()}", flush=True)


def keep_earlier(md, asof):
    """A new forecast for a round never overwrites one from an earlier day: that one moves to outputs/earlier_forecasts/."""
    f = PRED / f"matchday_{md:02d}.json"
    if not f.exists(): return
    made = pd.Timestamp(json.load(open(f))["data_until"]) + pd.Timedelta(days=1)
    if made >= pd.Timestamp(asof): return
    to = ROOT / f"outputs/earlier_forecasts/matchday_{md:02d}_{made.date()}"; to.mkdir(parents=True, exist_ok=True)
    for x in PRED.glob(f"matchday_{md:02d}*"): shutil.copy2(x, to / x.name)
    print(f"matchday {md}: the forecast of {made.date()} is kept in {to.relative_to(ROOT).as_posix()}")


def score(sch, X):
    """Rebuild every scoring file from the frozen forecasts and the results."""
    past = blend.load(); past = past[~past.neutral]; base = np.bincount(mt.outcome(past.hg, past.ag), minlength=3) / len(past)
    track, games = [], []
    for f in sorted(PRED.glob("matchday_??.json")):
        info = json.load(open(f)); md = info["matchday"]; b = str(f)[:-5]
        m = pd.read_csv(b + "_matches.csv"); m = m[m.matchday == md]; tb = pd.read_csv(b + "_table.csv").set_index("club")
        fin = pd.read_csv(b + "_final.csv"); fin = fin[fin.version == "blend"].set_index("club"); m = m.merge(sch[["home", "away", "hg", "ag"]], on=["home", "away"])
        done = m.hg.notna().all(); now = {}
        if done:
            up = sch[sch.matchday <= md]; names = sorted(set(sch.home)); disc = coef = None
            if md == 8:
                coef = workbook.table("teams").set_index("team").uefa_coefficient.reindex(names)
                disc = pd.Series(0.0, names).add(up.groupby("home").home_disciplinary.sum()).add(up.groupby("away").away_disciplinary.sum())
            now = dict(zip(names, S.League(names, up, up.iloc[:0], coef, disc).table(final=md == 8)[0][0])); games.append(m)
        for r in m.to_dict("records"):
            for side, (me, you) in (("H", ("home", "away")), ("A", ("away", "home"))):
                t = r[me]; d = dict(matchday=md, date=r["date"], team=t, opponent=r[you], venue=side, kind=info["kind"], forecast_date=info["data_until"])
                for ver in V:
                    ok = f"{ver}_home" in r and (ver != "market" or r["priced"])
                    for k, c in (("win", me), ("draw", "draw"), ("loss", you)): d[f"{ver}_{k}"] = r[f"{ver}_{c}"] if ok else np.nan
                d.update(model_gf=r[f"model_{me}_goals"], model_ga=r[f"model_{you}_goals"], pick_gf=r[f"pick_{me}_goals"], pick_ga=r[f"pick_{you}_goals"], pred_pos=tb.place[t], pred_pos_lo=tb.place_low[t], pred_pos_hi=tb.place_high[t])
                g, a = (r["hg"], r["ag"]) if side == "H" else (r["ag"], r["hg"])
                d.update(gf=g, ga=a, points=(3 if g > a else 1 if g == a else 0) if done else np.nan, actual_pos=now.get(t, np.nan), blend_top8=fin.top8[t], blend_top24=fin.top24[t])
                track.append(d)
    T = pd.DataFrame(track).sort_values(["matchday", "team"])
    for c in ("pred_pos", "pred_pos_lo", "pred_pos_hi", "gf", "ga", "points", "actual_pos"): T[c] = T[c].round().astype("Int64")
    T.to_csv(ROOT / "outputs/tracking.csv", index=False, float_format="%.4f")
    M = pd.concat(games, ignore_index=True); M[["hg", "ag"]] = M[["hg", "ag"]].astype(int)
    P = {v: M[[f"{v}_home", f"{v}_draw", f"{v}_away"]].to_numpy() for v in V}; P["elo"] = elo(M, X); P["average"] = np.tile(base, (len(M), 1)); rows = []
    for n, p in P.items():
        for md in [*sorted(M.matchday.unique()), "all"]:
            k = np.ones(len(M), bool) if md == "all" else (M.matchday == md).to_numpy(); k = k & ~np.isnan(p).any(1)
            rows.append(dict(forecast=n, matchday=md, games=k.sum(), **mt.scores(p[k] / p[k].sum(1, keepdims=True), M.hg[k], M.ag[k]), favourites_expected=p[k].max(1).mean()))
    pd.DataFrame(rows).to_csv(ROOT / "outputs/oos_this_season_scores.csv", index=False, float_format="%.4f")
    M.drop(columns=[c for c in M if c.startswith("our_") or c.startswith("draftk")]).to_csv(ROOT / "outputs/oos_this_season_matches.csv", index=False)
    return T, M, P


def elo(M, X):
    """Baseline: goals from the Elo gap alone."""
    e = X[(X.euro > 0) & (X.neutral == 0) & (X.date < START) & (X.date >= "2012-07-01")]
    A = np.c_[np.ones(len(e)), e.is_home, e.elo_diff / 400]; c = np.zeros(3)
    for _ in range(20): l = np.exp(A @ c); c += np.linalg.solve(A.T @ (A * l[:, None]), A.T @ (e.y - l))
    h = E.history(); h = h[(h.date >= START) & (h.comp == "UCL")]; row = {(x.home, x.away): i for i, x in zip(h.index, h.itertuples())}; id_ = E.ids()
    want = [row[(id_[a], id_[b])] for a, b in zip(M.home, M.away)]
    g = X[X.is_home == 1].set_index("row").elo_diff.reindex(want).to_numpy() / 400
    return mt.wdl(np.exp(c[0] + c[1] + c[2] * g), np.exp(c[0] - c[2] * g))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--asof", default=str(dt.date.today())); ap.add_argument("--sims", type=int, default=int(SET["simulations"]))
    a = ap.parse_args(); asof = pd.Timestamp(a.asof); sch = schedule(); h = E.history(); hs = h.reset_index(drop=True); assert (hs.index == h.index).all()
    first = pd.to_datetime(sch.groupby("matchday").date.min()); done = sch.groupby("matchday").hg.apply(lambda x: x.notna().all()); nxt = next((m for m in done.index if not done[m]), None)
    jobs = [(m, "replayed", first[m]) for m in done.index if done[m] and not (PRED / f"matchday_{m:02d}.json").exists()]
    if nxt and asof <= first[nxt]: jobs.append((nxt, "live", asof))
    elif nxt: print(f"matchday {nxt} has started: its forecast stays as it was")
    H = features.build(h, workbook.shots())               # only for the Elo comparison in the scores
    if jobs:
        g, w = style_history.games(), chances.load(); last = g[g.comp == "UCL"].date.max(); need = sch[sch.matchday < jobs[-1][0]].date.max()
        if last < pd.Timestamp(need): print(f"NOTE: the chances_by_game sheet stops at {last.date()} but games were played up to {pd.Timestamp(need).date()}. Run python update.py --style DIR to refresh it.")
        for m, k, day in jobs:
            if k == "live": keep_earlier(m, day)
            forecast(m, k, sch, h, g, day, w, a.sims)
    return score(sch, H)


if __name__ == "__main__":
    T, M, P = main(); s = pd.read_csv(ROOT / "outputs/oos_this_season_scores.csv")
    print(s.pivot(index="forecast", columns="matchday", values="logloss").sort_values("all").to_string())
