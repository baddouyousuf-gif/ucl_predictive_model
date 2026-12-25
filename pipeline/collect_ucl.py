"""Refresh Champions League league phase data from ESPN.

Writes ../data/ucl_results.csv, ucl_fixtures.csv, ucl_standings.csv,
ucl_match_odds_draftkings.csv and ucl_lineups.csv. Re-run after every round.
Expected goals are not in this feed; see ucl_xg_teams.csv for team totals.
"""
import collections, csv, datetime as dt, json
from concurrent.futures import ThreadPoolExecutor
from collect_season import DATA, TEAMS, espn, month_rows, write

MD_START = ["2026-09-08", "2026-10-13", "2026-10-20", "2026-11-03", "2026-11-24", "2026-12-08", "2027-01-19", "2027-01-27"]


def decimal(us):
    us = float(us)
    return round(1 + (us / 100 if us > 0 else 100 / -us), 4)


def standings(results):
    s = {t: collections.Counter() for t in TEAMS}
    opponents = collections.defaultdict(list)
    for r in results:
        for me, you, f, g, away in ((r["home"], r["away"], r["home_goals"], r["away_goals"], 0),
                                    (r["away"], r["home"], r["away_goals"], r["home_goals"], 1)):
            f, g, c = int(f), int(g), s[me]
            opponents[me].append(you)
            c["played"] += 1
            c["w"] += f > g; c["d"] += f == g; c["l"] += f < g
            c["gf"] += f; c["ga"] += g
            c["away_goals"] += f * away; c["away_wins"] += (f > g) * away
            side = "away" if away else "home"
            c["yellow"] += int(r[side + "_yellow"]); c["red"] += int(r[side + "_red"])
            c["disciplinary"] += int(r[side + "_disciplinary"])
    for c in s.values():
        c["gd"], c["pts"] = c["gf"] - c["ga"], 3 * c["w"] + c["d"]
    coef = {r["team"]: float(r["uefa_coefficient"]) for r in csv.DictReader(open(DATA / "teams.csv", encoding="utf-8"))}
    final = all(c["played"] == 8 for c in s.values())

    def key(t):
        c, o = s[t], [s[x] for x in opponents[t]]
        k = [-c[x] for x in ("pts", "gd", "gf", "away_goals", "w", "away_wins")]
        if final:
            k += [-sum(x[y] for x in o) for y in ("pts", "gd", "gf")] + [c["disciplinary"], -coef[t]]
        return (*k, t)
    return [{"pos": i, "team": t, **s[t]} for i, t in enumerate(sorted(TEAMS, key=key), 1)]


def timed(odds, done):
    """Stamp each price with when it was collected (UTC). Once a game has been played, the last price collected before it stays."""
    f = DATA / "ucl_match_odds_draftkings.csv"; now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    old = {(r["home"], r["away"]): r for r in csv.DictReader(open(f, encoding="utf-8"))} if f.exists() else {}; out = []
    for o in odds:
        was = old.get((o["home"], o["away"]), {})
        out.append({**o, "collected_at": now} if not done[(o["home"], o["away"])] else {**o, **was} if was.get("collected_at") else {**o, "collected_at": ""})
    return out


def main():
    months = ["202609", "202610", "202611", "202612", "202701"]
    games = [r for m in months for r in month_rows(("uefa.champions", m))]
    games = sorted((g for g in games if g["date"] <= "2027-01-31"), key=lambda g: (g["date"], g["home"]))
    assert len(games) == 144 and {g["home"] for g in games} == TEAMS
    with ThreadPoolExecutor(8) as pool:
        detail = dict(zip((g["id"] for g in games), pool.map(lambda g: espn("uefa.champions/summary?event=" + g["id"]), games)))
    odds, lineups = [], []
    for g in games:
        d = detail[g["id"]]
        g["matchday"] = sum(g["date"] >= x for x in MD_START)
        for p in d.get("pickcenter") or []:
            ml = [(p.get(k) or {}).get("moneyLine") for k in ("homeTeamOdds", "drawOdds", "awayTeamOdds")]
            if all(ml):
                h, x, a = map(decimal, ml)
                odds.append({**g, "firm": p["provider"]["name"], "home_odds": h, "draw_odds": x, "away_odds": a,
                             "total_line": p.get("overUnder"), "over_odds": decimal(p["overOdds"]) if p.get("overOdds") else "",
                             "under_odds": decimal(p["underOdds"]) if p.get("underOdds") else ""})
        if not g["done"]:
            continue
        by_id = {t["team"]["id"]: ("home" if t["homeAway"] == "home" else "away") for t in d["header"]["competitions"][0]["competitors"]}
        for t in d["boxscore"]["teams"]:
            side = by_id[t["team"]["id"]]
            v = {x["name"]: x["displayValue"] for x in t["statistics"]}
            g[side + "_yellow"], g[side + "_red"] = int(float(v["yellowCards"])), int(float(v["redCards"]))
            # UEFA Article 18: yellow 1, red 3, two yellows in one match 3 in total.
            # ESPN's yellow count already leaves out the first yellow of a player sent off for two.
            g[side + "_disciplinary"] = g[side + "_yellow"] + 3 * g[side + "_red"]
        for r in d["rosters"]:
            for p in r.get("roster", []):
                lineups.append({"matchday": g["matchday"], "date": g["date"], "team": g[r["homeAway"]], "formation": r.get("formation", ""),
                                "player": p["athlete"]["displayName"], "position": (p.get("position") or {}).get("abbreviation", ""),
                                "starter": int(bool(p.get("starter"))), "subbed_on": int(bool(p.get("subbedIn"))), "subbed_off": int(bool(p.get("subbedOut")))})
    played = [g for g in games if g["done"]]
    side_cols = [f"{s}_{k}" for k in ("yellow", "red", "disciplinary", "shots", "sot", "corners", "possession") for s in ("home", "away")]
    base = ["matchday", "date", "home", "away"]
    write("ucl_results.csv", base + ["home_goals", "away_goals"] + side_cols, played)
    write("ucl_fixtures.csv", base, [g for g in games if not g["done"]])
    write("ucl_standings.csv", ["pos", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "away_goals", "away_wins", "yellow", "red", "disciplinary"], standings(played))
    write("ucl_match_odds_draftkings.csv", base + ["firm", "home_odds", "draw_odds", "away_odds", "total_line", "over_odds", "under_odds", "collected_at"], timed(odds, {(g["home"], g["away"]): g["done"] for g in games}))
    write("ucl_lineups.csv", ["matchday", "date", "team", "formation", "player", "position", "starter", "subbed_on", "subbed_off"], lineups)


if __name__ == "__main__":
    main()
