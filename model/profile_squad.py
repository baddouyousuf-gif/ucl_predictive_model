"""The people side of a profile: how settled the team is, how much of it hangs on one or two players, and where they play.

A share of goals taken from few goals looks more extreme than it is: with four goals, someone always has a big share.
So each player's share starts from what his position and minutes would suggest and moves as goals come in.
All of it uses this season's league and European games. Domestic cups are not in the data.
"""
import re
import numpy as np, pandas as pd
from scipy.special import gammaln
from unidecode import unidecode
import profile_metrics as PM, workbook as W

STAR, STABLE = "Star or system", "Stability"
LINE = {"Goalkeeper": "GK", "Defender": "DEF", "Wing Back": "DEF", "Defensive Midfielder": "MID", "Midfielder": "MID", "Attacking Midfielder": "MID", "Attacker": "ATT", "Striker": "ATT"}


def players():
    """This season's games of the 36 clubs, one row per player, with his full name where the squad list has it."""
    p = pd.read_parquet(PM.STYLE / "player_match.parquet", filters=[("season", "in", list(PM.THIS_SEASON)), ("team_in_ucl36", "==", True)]); p["date"] = pd.to_datetime(p.date)
    p["line"] = p.position.map(LINE); usual = p[p.line.notna()].groupby(["player_id", "line"]).minutes.sum().reset_index().sort_values("minutes").drop_duplicates("player_id", keep="last").set_index("player_id").line
    p["line"] = p.player_id.map(usual).fillna("MID"); words = lambda n: re.sub(r"[^a-z ]", " ", unidecode(n).lower()).split(); full = {}
    for r in W.table("squads_availability").itertuples():
        w = words(r.player)
        if w:
            for k in {(r.team, w[0][0], w[-1]), (r.team, w[0][0], " ".join(w[1:]))} if len(w) > 1 else {(r.team, "", w[0])}: full.setdefault(k, set()).add(r.player)
    def name(t, n):
        w = words(n); k = [(t, w[0][0], " ".join(w[1:])), (t, w[0][0], w[-1])] if len(w) > 1 else [(t, "", w[0])] if w else []
        return next((next(iter(full[x])) for x in k if len(full.get(x, ())) == 1), n)
    ids = p.sort_values("date").drop_duplicates(["player_id", "team"], keep="last"); names = {(i, t): name(t, n) for i, t, n in zip(ids.player_id, ids.team, ids.player)}
    p["name"] = [names[k] for k in zip(p.player_id, p.team)]; return p


def dirichlet_shares(counts, base, k, draws=4000):
    """Samples of every player's true share, given his count and a starting guess worth k goals."""
    return np.random.default_rng(7).dirichlet(counts + k * base + 1e-6, draws)


def strength(groups):
    """How many goals the starting guess is worth, chosen to make all clubs' counts most likely."""
    best = None
    for k in np.geomspace(1, 200, 40):
        ll = sum(gammaln(k) - gammaln(k + c.sum()) + (gammaln(c + k * b) - gammaln(k * b)).sum() for c, b in groups)
        if best is None or ll > best[0]: best = (ll, k)
    return best[1]


def season_totals(teams):
    """League and Champions League goals from the squad list, for clubs whose league games are not in the pass-by-pass data."""
    q = W.table("squads_availability"); q = q[q.team.isin(teams)]
    return pd.DataFrame(dict(team=q.team, player_id=q.player, name=q.player, line=q.position, minutes=q.league_minutes.fillna(0) + q.ucl_minutes.fillna(0), goals=q.goals.fillna(0)))


def reliance(p, instead=None):
    """Star reliance: rows of (team, key, value, error, raw, star). instead: goal totals that replace those counted from p."""
    out = []; t = p.groupby(["team", "player_id"]).agg(name=("name", "last"), line=("line", "last"), minutes=("minutes", "sum"), goals=("goals", "sum")).reset_index()
    if instead is not None: t = pd.concat([t[~t.team.isin(instead.team)], instead], ignore_index=True)
    t = t[t.minutes > 0].copy()
    rate = t.groupby("line").goals.sum() / t.groupby("line").minutes.sum(); t["base"] = (t.line.map(rate) * t.minutes).clip(lower=1e-4)
    g = {n: (x["goals"].to_numpy(float), (x["base"] / x["base"].sum()).to_numpy(), x["name"].to_numpy()) for n, x in t.groupby("team")}
    k = strength([(c, b) for c, b, _ in g.values()])
    for n, (c, b, names) in g.items():
        s = dirichlet_shares(c, b, k); i = np.lexsort((s.mean(0), c))[-1]; spread = 1 / (s ** 2).sum(1)
        out += [(n, "star_goals", 100 * s[:, i].mean(), 100 * s[:, i].std(), 100 * c[i] / c.sum() if c.sum() else np.nan, names[i]), (n, "scorers", spread.mean(), spread.std(), np.nan, None)]
    # chances: shots taken plus passes that made them. Error from resampling games.
    p = p.assign(inv=p.npxg + p.xa); rng = np.random.default_rng(7)
    for n, x in p.groupby("team"):
        m = x.pivot_table(index="match_id", columns="player_id", values="inv", aggfunc="sum", fill_value=0.0); v = m.to_numpy(); tot = v.sum(0); nm = x.groupby("player_id")["name"].last()
        w = rng.multinomial(len(v), np.full(len(v), 1 / len(v)), 500) @ v; sh = w / w.sum(1, keepdims=True); i = tot.argmax(); o = np.sort(tot)[::-1]
        out += [(n, "star_chances", 100 * tot[i] / tot.sum(), 100 * sh[:, i].std(), np.nan, nm[m.columns[i]]), (n, "top3_chances", 100 * o[:3].sum() / tot.sum(), 100 * np.sort(sh, 1)[:, -3:].sum(1).std(), np.nan, None)]
        f = x[x.line != "GK"].groupby("player_id").touches.sum(); i = f.idxmax(); by = x.groupby("match_id").touches.sum(); one = x[x.player_id == i].set_index("match_id").touches.reindex(by.index).fillna(0) / by
        out.append((n, "star_touches", 100 * f[i] / x.touches.sum(), 100 * one.std() / np.sqrt(len(one)), np.nan, nm[i]))
    return pd.DataFrame(out, columns=["team", "key", "value", "error", "raw_average", "star"])


def stability(p, g, cut):
    """p: player rows, g: game rows (with formation), both already cut at the date."""
    out = []; boss = W.table("coaches"); boss["first"] = pd.to_datetime(boss.first_league_match); boss = boss[boss["first"] < cut].sort_values("first"); extra = {}
    for n, x in p.groupby("team"):
        xi = [set(d[d.starter].player_id) for _, d in x.sort_values("date").groupby("date")]; xi = [s for s in xi if len(s) == 11]; ch = np.array([11 - len(a & b) for a, b in zip(xi, xi[1:])], float); k = len(ch)
        mins = x.groupby("player_id").minutes.sum().sort_values(ascending=False); f = g[g.team == n].sort_values("date").formation.dropna().astype(str); top = f.value_counts(); q = (top.iloc[0] + 1) / (len(f) + 2)
        c = boss[boss.team == n]
        if k > 1: out.append((n, "changes", ch.mean(), ch.std(ddof=1) / np.sqrt(k)))
        out += [(n, "core", 100 * mins.head(11).sum() / mins.sum(), np.nan), (n, "used", float((mins > 0).sum()), np.nan), (n, "formation_share", 100 * top.iloc[0] / len(f), 100 * np.sqrt(q * (1 - q) / (len(f) + 3))), (n, "formations", float(len(top)), np.nan),
                (n, "back_three", 100 * f.str[0].isin(["3", "5"]).mean(), np.nan)] + ([(n, "coaches", float(len(c)), np.nan)] if len(c) else [])
        extra[n] = dict(main_formation="-".join(top.index[0]), coach=c.coach.iloc[-1] if len(c) else None, coach_since=str(c["first"].iloc[-1])[:10] if len(c) > 1 else "start of the season")
    return pd.DataFrame(out, columns=["team", "key", "value", "error"]), extra


def swing(f, d, clubs, prior=10):
    """How far performances jump around what the opponent and venue suggest: expected goals for minus against, less the same as predicted."""
    d = d[d.season.isin(PM.THIS_SEASON) & (d.team.isin(clubs) | d.opp.isin(clubs))]; v, _ = f.value(np.array([f.row(r.team, r.opp, europe=r.europe, venue=r.venue, comp=r.comp) for r in d.itertuples()]))
    r = pd.Series((d.y - v).to_numpy(), index=pd.MultiIndex.from_arrays([d.date, d.team, d.opp])); r = r[~r.index.duplicated()]
    diff = pd.DataFrame([(t, x - r[(day, o, t)]) for (day, t, o), x in r.items() if t in clubs and (day, o, t) in r.index], columns=["team", "x"]); g = diff.groupby("team").x; pool = (diff.x ** 2).mean()
    s = np.sqrt((prior * pool + g.apply(lambda x: (x ** 2).sum())) / (prior + g.size())); return pd.DataFrame(dict(team=s.index, key="swing", value=s.to_numpy(), error=(s / np.sqrt(2 * (prior + g.size()))).to_numpy()))


# key: (group, name, unit, high is better)
NAMES = {
    "star_goals": (STAR, "Top scorer's share of goals", "%", "neither"), "scorers": (STAR, "How many players the goals are spread over", "players", "neither"),
    "star_chances": (STAR, "Main man's share of chances (shots and the passes before them)", "%", "neither"), "top3_chances": (STAR, "Top three players' share of chances", "%", "neither"),
    "star_touches": (STAR, "Busiest player's share of touches", "%", "neither"),
    "changes": (STABLE, "Changes to the starting eleven per game", "players", "neither"), "core": (STABLE, "Minutes played by the eleven most used", "%", "neither"), "used": (STABLE, "Players used", "players", "neither"),
    "formation_share": (STABLE, "Games in the main formation", "%", "neither"), "formations": (STABLE, "Formations used", "formations", "neither"), "back_three": (STABLE, "Games with three or five at the back", "%", "neither"),
    "coaches": (STABLE, "Coaches this season", "coaches", "neither"), "swing": (STABLE, "Swing in performance from game to game", "expected goals", "no")}


def positions(p, least=.2):
    """Average place on the pitch of everyone with a fifth of the possible minutes, from his touches in games he started."""
    out = []
    for n, x in p.groupby("team"):
        full = x.match_id.nunique() * 90; s = x[x.starter & x.avg_x.notna() & (x.touches > 0)]
        for i, y in s.groupby("player_id"):
            mins = x[x.player_id == i].minutes.sum()
            if mins < least * full: continue
            w = y.touches; pos = y.groupby("position").minutes.sum().idxmax()
            out.append(dict(team=n, player=y["name"].iloc[-1], position=pos, avg_x=(y.avg_x * w).sum() / w.sum(), avg_y=(y.avg_y * w).sum() / w.sum(), minutes=mins, starts=len(y), touches_per_90=90 * w.sum() / y.minutes.sum(),
                            main_eleven=0, games=x.match_id.nunique()))
    d = pd.DataFrame(out).sort_values(["team", "starts", "minutes"], ascending=[True, False, False]); d["main_eleven"] = (d.groupby("team").cumcount() < 11).astype(int); return d


def heat():
    """Share of a club's touches, and of its defensive actions, in each zone. x 1 = own goal, y 1 = the attacking team's right."""
    z = pd.read_parquet(PM.STYLE / "zones.parquet", filters=[("season", "in", list(PM.THIS_SEASON)), ("team_in_ucl36", "==", True)]); n = z.groupby("team").match_id.nunique()
    z = z.groupby(["kind", "team", "zone_x", "zone_y"]).n.sum().unstack(["zone_x", "zone_y"], fill_value=0); z = z.div(z.sum(1), axis=0); avg = z.groupby("kind").transform("mean")
    d = pd.DataFrame(dict(share=z.stack(["zone_x", "zone_y"], future_stack=True), average_of_36=avg.stack(["zone_x", "zone_y"], future_stack=True))).reset_index(); d["compared_with_average"] = d.share / d.average_of_36
    d["games"] = d.team.map(n); return d
