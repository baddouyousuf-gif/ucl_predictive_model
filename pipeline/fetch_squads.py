"""Download the raw pages behind squads_availability.csv.

Usage: python fetch_squads.py CACHE_DIR
Team pages, stat feeds, UEFA Fantasy and SoccerNews are always downloaded again.
Finished match pages never change, so they are kept from the previous run.
"""
import concurrent.futures as cf, csv, json, pathlib, re, subprocess, sys

CACHE = pathlib.Path(sys.argv[1])
FOTMOB = "https://www.fotmob.com"
UEFA = "https://gaming.uefa.com/en/uclfantasy/services/feeds/players/players_90_en_{}.json"
SOCCERNEWS = "https://www.soccernews.com/soccer-stats/uefa-champions-league/injuries-suspensions/"
STATS = {"mins_played", "goals", "goal_assist", "rating"}
RECENT = 5          # non-Champions League matches per club
with open(pathlib.Path(__file__).parent / "downloads/ucl_fixtures.csv", encoding="utf-8") as f:
    NEXT_MATCHDAY = min([int(r["matchday"]) for r in csv.DictReader(f)], default=8)   # used in the UEFA Fantasy feed address


def get(url):
    r = subprocess.run(["curl", "-sSfL", "--compressed", "--retry", "3", "--max-time", "60", url],
                       capture_output=True, check=True)
    return r.stdout.decode()


def page_props(html):
    m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    data = json.loads(m[1])["props"]
    return data["pageProps"], data


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False))


def fetch_match(item):
    mid, url = item
    out = CACHE / "matches" / f"{mid}.json"
    if out.exists():
        return
    p, _ = page_props(get(FOTMOB + url.split("#")[0]))
    if str(p["general"]["matchId"]) != str(mid):   # address shared by both legs of a pairing
        print("wrong match served for", mid, url)
        return
    c, g = p["content"], p["general"]
    minutes = {}
    for pid, s in (c.get("playerStats") or {}).items():
        for block in s["stats"]:
            v = block["stats"].get("Minutes played")
            if v:
                minutes[pid] = v["stat"]["value"]
    save(out, {"id": mid, "date": g["matchTimeUTCDate"], "league": g["parentLeagueId"],
               "lineup": c.get("lineup"), "minutes": minutes})


def fetch_team(item):
    tid, name = item
    slug = re.sub(r"[^a-z]+", "-", name.lower()).strip("-") or "team"
    props, data = page_props(get(f"{FOTMOB}/teams/{tid}/squad/{slug}"))
    t = next(iter(props["fallback"].values()))
    fixtures = t["fixtures"]["allFixtures"]["fixtures"]
    save(CACHE / "teams" / f"{tid}.json", {"name": name, "squad": t.get("squad"), "stats": t.get("stats"),
         "overview": {k: (t.get("overview") or {}).get(k) for k in ("coachHistory", "lastLineupStats")},
         "fixtures": fixtures})
    if tid == "9823":   # the injury wording is the same on every page
        save(CACHE / "injury_names.json",
             dict(re.findall(r'"injury_(\d+)":\s*"([^"]+)"', json.dumps(data, ensure_ascii=False))))
    done = [f for f in fixtures if f["status"].get("finished")
            and f["tournament"]["name"] not in ("Club Friendlies", "Champions League")]
    feeds = {p["fetchAllUrl"] for p in (t.get("stats") or {}).get("players") or [] if p["name"] in STATS}
    return feeds, {str(f["id"]): f["pageUrl"] for f in done[-RECENT:]}


def main():
    league, _ = page_props(get(FOTMOB + "/leagues/42/table/champions-league"))
    ucl = [m for m in league["fixtures"]["allMatches"] if m["status"].get("finished")]
    matches = {str(m["id"]): m["pageUrl"] for m in ucl}
    teams = {}
    for m in league["fixtures"]["allMatches"]:
        for s in ("home", "away"):
            teams[m[s]["id"]] = m[s]["name"]
    feeds = set()
    with cf.ThreadPoolExecutor(4) as ex:
        for feed, recent in ex.map(fetch_team, teams.items()):
            feeds |= feed
            matches.update(recent)
        for u, text in zip(sorted(feeds), ex.map(get, sorted(feeds))):
            save(CACHE / "stats" / ("_".join(u.split("/")[-4:])), json.loads(text))
    (CACHE / "uefa_fantasy.json").write_text(get(UEFA.format(NEXT_MATCHDAY)))
    (CACHE / "soccernews.html").write_text(get(SOCCERNEWS))
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(fetch_match, matches.items()))
    print(len(teams), "teams,", len(feeds), "feeds,", len(matches), "matches")


main()
