"""Fill in the dates Wikipedia leaves out: league games in Azerbaijan, Czechia, Slovakia and Ukraine.

FotMob lists the same games with kick-off times. A date is used only when both clubs and the score agree.
Run after collect_season.py. Rewrites pipeline/downloads/domestic_results.csv.
"""
import json, re, subprocess
from pathlib import Path
import numpy as np, pandas as pd
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment
from unidecode import unidecode

FILE = Path(__file__).resolve().parent / "downloads/domestic_results.csv"
LEAGUES = {"Czech First League": "122", "Slovak First League": "176", "Ukrainian Premier League": "441", "Azerbaijan Premier League": "262"}


def fixtures(league):
    html = subprocess.run(["curl", "-sSfL", "--compressed", "--retry", "3", "-m", "60", f"https://www.fotmob.com/leagues/{league}/fixtures"], capture_output=True, text=True, check=True).stdout
    page = json.loads(re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)[1])["props"]["pageProps"]; out = []
    for m in page["fixtures"]["allMatches"]:
        s = m["status"]
        if s.get("finished") and s.get("scoreStr"): out.append((s["utcTime"][:10], m["home"]["name"], m["away"]["name"], *map(int, s["scoreStr"].split(" - "))))
    return pd.DataFrame(out, columns=["date", "home", "away", "hg", "ag"])


def same_clubs(ours, theirs):
    """Pair up two lists of club names, best total match."""
    a, b = sorted(ours), sorted(theirs); clean = lambda x: unidecode(x).lower()
    s = np.array([[fuzz.WRatio(clean(x), clean(y)) for y in b] for x in a]); i, j = linear_sum_assignment(-s)
    return {a[x]: b[y] for x, y in zip(i, j)}


def main():
    d = pd.read_csv(FILE); d["date"] = d.date.astype(object); before = d.date.isna().sum()
    for name, league in LEAGUES.items():
        k = d.index[(d.competition == name) & d.date.isna()]
        if not len(k): continue
        f = fixtures(league); club = same_clubs(set(d.home[k]) | set(d.away[k]), set(f.home) | set(f.away)); used = set(); missed = []
        for i in k:
            r = d.loc[i]; g = f[(f.home == club[r.home]) & (f.away == club[r.away]) & (f.hg == r.home_goals) & (f.ag == r.away_goals) & ~f.index.isin(used)]
            if len(g): d.loc[i, "date"] = g.date.iloc[0]; used.add(g.index[0])
            else: missed.append(f"{r.home} {r.home_goals:.0f}-{r.away_goals:.0f} {r.away}")
        print(f"{name}: {len(k) - len(missed)} of {len(k)} dated" + (f"; not found: {missed}" if missed else ""))
    d.to_csv(FILE, index=False); print(f"games without a date: {before} -> {d.date.isna().sum()}")


if __name__ == "__main__":
    main()
