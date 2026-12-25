"""Refresh this season's club results from ESPN, football-data.co.uk and Wikipedia.

Writes ../data/domestic_results.csv, domestic_tables.csv, domestic_match_odds.csv,
cup_results.csv and european_results.csv. Re-run after every round.
Usage: python collect_season.py [--through 202612]
"""
import argparse, csv, json, re, subprocess, time, collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "pipeline/downloads"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
WIKI = "https://en.wikipedia.org/w/index.php"
LEAGUES = {"eng.1": "Premier League", "esp.1": "LaLiga", "ita.1": "Serie A", "ger.1": "Bundesliga",
           "fra.1": "Ligue 1", "por.1": "Primeira Liga", "ned.1": "Eredivisie", "bel.1": "Belgian Pro League",
           "tur.1": "Super Lig", "gre.1": "Super League Greece", "aut.1": "Austrian Bundesliga", "nor.1": "Eliteserien"}
CUPS = {"eng.fa": "FA Cup", "eng.league_cup": "EFL Cup", "eng.charity": "Community Shield", "esp.copa_del_rey": "Copa del Rey",
        "ita.coppa_italia": "Coppa Italia", "ita.super_cup": "Supercoppa Italiana", "ger.dfb_pokal": "DFB-Pokal",
        "ger.super_cup": "German Super Cup", "fra.coupe_de_france": "Coupe de France", "fra.super_cup": "Trophee des Champions",
        "por.taca.portugal": "Taca de Portugal", "ned.cup": "KNVB Beker", "ned.supercup": "Johan Cruyff Shield"}
EURO = {"uefa.champions": "UEFA Champions League", "uefa.champions_qual": "UEFA Champions League qualifying",
        "uefa.europa": "UEFA Europa League", "uefa.europa_qual": "UEFA Europa League qualifying",
        "uefa.europa.conf": "UEFA Conference League", "uefa.europa.conf_qual": "UEFA Conference League qualifying",
        "uefa.super_cup": "UEFA Super Cup"}
WIKI_LEAGUES = {"Czech First League": "2026–27_Czech_First_League", "Slovak First League": "2026–27_Slovak_First_Football_League",
                "Ukrainian Premier League": "2026–27_Ukrainian_Premier_League",
                "Azerbaijan Premier League": "2026–27_Azerbaijan_Premier_League"}
NAMES = {"Internazionale": "Inter Milan", "AS Roma": "Roma", "FC Porto": "Porto", "Atlético Madrid": "Atletico Madrid",
         "Bodø/Glimt": "Bodo/Glimt", "Feyenoord Rotterdam": "Feyenoord", "LASK Linz": "LASK", "Sabah FK": "Sabah",
         "Viking FK": "Viking"}
TEAMS = {r["team"] for r in csv.DictReader(open(DATA / "teams.csv", encoding="utf-8"))}


def curl(args, tries=4):
    for k in range(tries):
        out = subprocess.run(["curl", "-s", "-L", "--compressed", "-m", "40", "-w", "\n%{http_code}", *args],
                             capture_output=True, text=True).stdout
        body, _, code = out.rpartition("\n")
        if code == "200":
            return body
        if code in ("400", "404"):
            return None
        time.sleep((30 if code == "429" else 8) * (k + 1))      # 429: the site wants fewer requests
    raise RuntimeError(f"{args[-1]} failed: HTTP {code}")


def espn(path):
    body = curl([ESPN + path])
    return json.loads(body) if body else None


def month_rows(job):
    code, month = job
    d = espn(f"{code}/scoreboard?dates={month}&limit=500")
    rows = []
    for e in (d or {}).get("events", []):
        c = e["competitions"][0]
        side = {t["homeAway"]: t for t in c["competitors"]}
        st = e["status"]["type"]
        row = {"id": e["id"], "code": code, "date": e["date"][:10], "status": st["name"], "done": bool(st.get("completed")),
               "neutral": int(bool(c.get("neutralSite")))}
        for s in ("home", "away"):
            t = side[s]
            stats = {x["name"]: x["displayValue"] for x in t.get("statistics", [])}
            row[s] = NAMES.get(t["team"]["displayName"], t["team"]["displayName"])
            row[s + "_goals"] = t.get("score")
            has = float(stats.get("totalShots") or 0) > 0
            for k, n in (("shots", "totalShots"), ("sot", "shotsOnTarget"), ("corners", "wonCorners"), ("possession", "possessionPct")):
                row[f"{s}_{k}"] = stats.get(n, "") if has else ""
        rows.append(row)
    return rows


def write(name, cols, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def wiki_league(name, title):
    text = curl(["-A", "Mozilla/5.0 (compatible; research-script)", "-G", WIKI, "--data-urlencode", f"title={title}", "-d", "action=raw"])
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    label = {}
    for code, link in re.findall(r"\|\s*name_([^\s=]+)\s*=\s*\[\[([^\]]+)\]\]", text):
        label.setdefault(code, link.split("|")[-1])
    canon = {"Shakhtar": "Shakhtar Donetsk"}
    nm = lambda c: canon.get(label[c], label[c])
    as_of = re.findall(r"\|\s*update\s*=\s*(\d+ \w+ \d{4})", text)[0]
    as_of = time.strftime("%Y-%m-%d", time.strptime(as_of, "%d %B %Y"))
    res = [(nm(h), nm(a), int(x), int(y)) for h, a, x, y in
           re.findall(r"\|\s*match\d?_([^\s_=]+)_([^\s_=]+)\s*=\s*(?:\[\[[^\]|]*\|)?(\d+)\s*[–-]\s*(\d+)", text)]
    published = {}
    for c in label:
        v = [re.search(rf"\|\s*{k}_{re.escape(c)}\s*=\s*(\d+)", text) for k in ("win", "draw", "loss", "gf", "ga")]
        if all(v):
            published[nm(c)] = tuple(int(m[1]) for m in v)
    return as_of, res, published


def table(results):
    t = collections.defaultdict(lambda: [0] * 5)
    for h, a, x, y in results:
        for team, f, g in ((h, x, y), (a, y, x)):
            r = t[team]
            r[0 if f > g else 1 if f == g else 2] += 1
            r[3] += f
            r[4] += g
    return t


FD = {"E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1", "F1": "fra.1", "P1": "por.1", "N1": "ned.1", "B1": "bel.1",
      "T1": "tur.1", "G1": "gre.1"}
FIRMS = {"B365": "bet365", "BFD": "Betfred", "BV": "BetVictor", "BW": "bwin", "PP": "Paddy Power", "SKB": "Sky Bet",
         "BFE": "Betfair Exchange", "Max": "market best", "Avg": "market average"}


def football_data(code):
    text = curl([f"https://football-data.co.uk/mmz4281/2627/{code}.csv"]).lstrip("\ufeff")
    rows = [r for r in csv.DictReader(text.splitlines()) if r.get("HomeTeam")]
    for r in rows:
        r["iso"] = "-".join(reversed(r["Date"].split("/")))
    return FD[code], rows


def attach_football_data(played):
    """Add xG and cards to league games, matching the two sources' team names by date and score."""
    odds = []
    day = lambda d: time.mktime(time.strptime(d, "%Y-%m-%d")) / 86400
    with ThreadPoolExecutor(5) as pool:
        feeds = list(pool.map(football_data, FD))
    for code, rows in feeds:
        ours = [r for r in played if r["code"] == code]
        votes = collections.defaultdict(collections.Counter)
        for f in rows:
            for r in ours:
                if (f["FTHG"], f["FTAG"]) == (r["home_goals"], r["away_goals"]) and abs(day(f["iso"]) - day(r["date"])) < 1.6:
                    votes[f["HomeTeam"]][r["home"]] += 1
                    votes[f["AwayTeam"]][r["away"]] += 1
        name = {k: v.most_common(1)[0][0] for k, v in votes.items()}
        assert len(set(name.values())) == len(name), (code, name)
        index = {(r["home"], r["away"]): r for r in ours}
        for f in rows:
            r = index.get((name[f["HomeTeam"]], name[f["AwayTeam"]]))
            if r is None or (r["home_goals"], r["away_goals"]) != (f["FTHG"], f["FTAG"]):
                print("CHECK football-data and ESPN disagree:", code, f["Date"], f["HomeTeam"], f["FTHG"], f["FTAG"], f["AwayTeam"], "| ESPN:", r and (r["home"], r["home_goals"], r["away_goals"], r["away"]))
                continue
            r["home_xg"], r["away_xg"] = f.get("HxG", ""), f.get("AxG", "")
            r["home_red"], r["away_red"] = f["HR"], f["AR"]
            for p, firm in FIRMS.items():
                o = {k: f.get(f"{p}{k}", "") for k in ("H", "D", "A", "CH", "CD", "CA")}
                if o["H"] or o["CH"]:
                    odds.append({**r, "firm": firm, "home_odds": o["H"], "draw_odds": o["D"], "away_odds": o["A"],
                                 "home_close": o["CH"], "draw_close": o["CD"], "away_close": o["CA"]})
    return odds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--through", default=time.strftime("%Y%m"))
    last = ap.parse_args().through
    months = [f"{y}{m:02d}" for y in (2026, 2027) for m in range(1, 13)]
    jobs = [(c, m) for c in {**LEAGUES, **CUPS, **EURO} for m in months
            if (("202603" if c == "nor.1" else "202607") <= m <= last)]
    seen = {}
    with ThreadPoolExecutor(10) as pool:
        for rows in pool.map(month_rows, jobs):
            for r in rows:
                seen[(r["code"], r["id"])] = r
    played = sorted((r for r in seen.values() if r["done"]), key=lambda r: (r["date"], r["code"], r["home"]))
    for r in played:
        r["competition"] = {**LEAGUES, **CUPS, **EURO}[r["code"]]
        r["decided_in"] = {"STATUS_FINAL_AET": "extra time", "STATUS_FINAL_PEN": "penalties"}.get(r["status"], "90 min")
        r["source"] = "ESPN"
    stats = [f"{s}_{k}" for k in ("shots", "sot", "corners", "possession") for s in ("home", "away")]
    dom = [r for r in played if r["code"] in LEAGUES]
    odds = attach_football_data(dom)
    print("league games with xG:", sum(bool(r.get("home_xg")) for r in dom), "of", len(dom))
    tables = []
    for code, name in LEAGUES.items():
        mine = [r for r in dom if r["code"] == code]
        for team, v in table([(r["home"], r["away"], int(r["home_goals"]), int(r["away_goals"])) for r in mine]).items():
            tables.append((name, max(r["date"] for r in mine), team, *v))
    wiki_rows = []
    for name, title in WIKI_LEAGUES.items():
        as_of, res, published = wiki_league(name, title)
        built = table(res)
        for team, v in published.items():
            if tuple(built[team]) != v:
                print(f"CHECK {name} {team}: results give {tuple(built[team])}, published table {v}")
        for h, a, x, y in res:
            wiki_rows.append({"date": "", "competition": name, "home": h, "away": a, "home_goals": x, "away_goals": y,
                              "decided_in": "90 min", "neutral": 0, "source": f"Wikipedia, updated {as_of}"})
        for team, v in (published or built).items():
            tables.append((name, as_of, team, *v))
        time.sleep(6)
    base = ["date", "competition", "home", "away", "home_goals", "away_goals"]
    write("domestic_match_odds.csv", ["date", "competition", "home", "away", "firm", "home_odds", "draw_odds", "away_odds", "home_close", "draw_close", "away_close"], odds)
    write("domestic_results.csv", base + ["home_xg", "away_xg", "home_red", "away_red"] + stats + ["neutral", "decided_in", "source"], dom + wiki_rows)
    write("cup_results.csv", base + stats + ["neutral", "decided_in", "source"], [r for r in played if r["code"] in CUPS])
    write("european_results.csv", base + stats + ["neutral", "decided_in", "source"], [r for r in played if r["code"] in EURO])
    out = []
    for lg, as_of, team, w, d, l, gf, ga in tables:
        out.append({"league": lg, "as_of": as_of, "team": team, "played": w + d + l, "w": w, "d": d, "l": l, "gf": gf, "ga": ga,
                    "gd": gf - ga, "pts": 3 * w + d})
    out.sort(key=lambda r: (r["league"], -r["pts"], -r["gd"], -r["gf"]))
    write("domestic_tables.csv", ["league", "as_of", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts"], out)
    missing = TEAMS - {r["team"] for r in out}
    print("Champions League teams missing from a domestic table:", missing or "none")


if __name__ == "__main__":
    main()
