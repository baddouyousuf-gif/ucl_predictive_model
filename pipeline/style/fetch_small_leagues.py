"""Possession and shots for Shakhtar Donetsk and Sabah's league games, from FotMob match pages.

Usage: python pipeline/style/fetch_small_leagues.py CACHE_DIR OUT.csv

The event data has no passes or shots for the Ukrainian and Azerbaijani leagues, so these are the only style numbers there.
One page per game, two seconds apart, and played games are kept in CACHE_DIR so they are read once.
"""
import csv, json, re, subprocess, sys, time, unicodedata
from pathlib import Path

TEAMS = {"Shakhtar Donetsk": ("9728", "Ukrainian_Premier_League"), "Sabah": ("951893", "Azerbaijan_Premier")}
KEYS = {"BallPossesion": "possession", "total_shots": "shots", "ShotsOnTarget": "shots_on_target", "corners": "corners", "expected_goals": "xg", "accurate_passes": "passes_completed", "fouls": "fouls", "Offsides": "offsides"}


def plain(name): return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()


def page(url, path=None):
    if path and path.exists(): html = path.read_text(encoding="utf-8")
    else:
        time.sleep(2)
        html = subprocess.run(["curl", "-sSfL", "--compressed", "--retry", "2", "-m", "60", url], capture_output=True, text=True, check=True).stdout
        if path: path.write_text(html, encoding="utf-8")
    return json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S).group(1))["props"]["pageProps"]


def main():
    cache, out = Path(sys.argv[1]), Path(sys.argv[2]); cache.mkdir(parents=True, exist_ok=True); rows = []
    for club, (tid, comp) in TEAMS.items():
        data = page(f"https://www.fotmob.com/teams/{tid}/fixtures")["fallback"][f"team-{tid}"]
        for f in data["fixtures"]["allFixtures"]["fixtures"]:
            if not f["status"].get("finished") or f["tournament"]["leagueId"] != data["details"]["primaryLeagueId"]: continue
            date = f["status"]["utcTime"][:10]
            if date < "2026-07-01": continue
            p = page("https://www.fotmob.com" + f["pageUrl"].split("#")[0], cache / f"{f['id']}.html")
            if str(p["general"]["matchId"]) != str(f["id"]): print("no statistics, the page shows the pair's other game:", f["pageUrl"]); p = {"content": {}}
            stats = {}
            for g in (((p["content"].get("stats") or {}).get("Periods") or {}).get("All") or {}).get("stats", []):
                for s in g["stats"]:
                    if s["key"] in KEYS and s["key"] not in stats: stats[s["key"]] = [r.get("value") for r in s.get("rawStats") or [{}, {}]]
            for i, side in enumerate(("home", "away")):
                me, you = f[side], f["away" if i == 0 else "home"]
                rows.append({"match_id": f"fotmob-{f['id']}", "season": "2026-2027", "date": date, "competition": comp, "team": club if str(me["id"]) == tid else plain(me["name"]), "opponent": club if str(you["id"]) == tid else plain(you["name"]),
                             "team_in_ucl36": str(me["id"]) == tid, "venue": side, "goals": me["score"], "goals_against": you["score"], **{v: (stats.get(k) or [None, None])[i] for k, v in KEYS.items()}})
    with open(out, "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, list(rows[0])); w.writeheader(); w.writerows(rows)
    print(len(rows) // 2, "games")


if __name__ == "__main__": main()
