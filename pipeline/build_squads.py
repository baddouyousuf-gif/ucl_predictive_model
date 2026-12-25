"""Build squads_availability.csv, ucl_player_minutes.csv and coaches.csv from the pages saved by fetch_squads.py.

Usage: python build_squads.py CACHE_DIR DATA_DIR AS_OF(YYYY-MM-DD)
"""
import collections, csv, datetime as dt, difflib, html, json, math, pathlib, re, sys, unicodedata

import numpy as np
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "model"))
import workbook

CACHE, DATA = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
AS_OF = dt.date.fromisoformat(sys.argv[3])
MATCHDAYS = {"md7": dt.date(2027, 1, 20), "md8": dt.date(2027, 1, 27)}
UCL = 42
REPORT_DAYS = 10   # hand-entered injury reports older than this are ignored
RENAME = {"Atlético Madrid": "Atletico Madrid", "Bayern München": "Bayern Munich", "Bodø/Glimt": "Bodo/Glimt",
          "FC Porto": "Porto", "Fenerbahçe": "Fenerbahce", "Inter": "Inter Milan", "Sabah FK": "Sabah"}
UEFA_TEAM = {"Man City": "Manchester City", "Bayern München": "Bayern Munich", "Paris": "Paris Saint-Germain",
             "Atleti": "Atletico Madrid", "Inter": "Inter Milan", "Man Utd": "Manchester United",
             "B. Dortmund": "Borussia Dortmund", "Fenerbahçe": "Fenerbahce", "Stuttgart": "VfB Stuttgart",
             "Leipzig": "RB Leipzig", "Bodø/Glimt": "Bodo/Glimt", "PSV": "PSV Eindhoven",
             "Slavia Praha": "Slavia Prague", "Shakhtar": "Shakhtar Donetsk", "S. Bratislava": "Slovan Bratislava"}
NEWS_TEAM = {"SSC Napoli": "Napoli", "Dortmund": "Borussia Dortmund", "Inter": "Inter Milan", "Bodo-Glimt": "Bodo/Glimt",
             "CF Villarreal": "Villarreal", "Paris Saint Germain": "Paris Saint-Germain", "Atlético Madrid": "Atletico Madrid"}
# UEFA list name -> FotMob name, where the two sites use names too different to match automatically
ALIAS = {"Minjae Kim": "Kim Min-Jae", "Tasos Douvikas": "Anastasios Douvikas", "Zini": "Zine", "Joao Victor Tornich": "Alemão",
         "Cucho Hernandez": "Juan Hernández", "Samu": "Samuel Aghehowa", "Adeagan Goffi": "Maxima Goffi", "Mika Medina": "Mika Mármol"}
GROUP = {"keepers": "GK", "defenders": "DEF", "midfielders": "MID", "attackers": "ATT"}
USUAL = {0: "GK", 1: "DEF", 2: "MID", 3: "ATT"}
SKILL = {1: "GK", 2: "DEF", 3: "MID", 4: "ATT"}
CENTRE = {"GK": (.5, .1), "DEF": (.5, .29), "MID": (.5, .49), "ATT": (.5, .75)}
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}


def load(p):
    return json.loads((CACHE / p).read_text())


def norm(s):
    s = s.translate(str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ı": "i", "ð": "d",
                                   "æ": "ae", "Æ": "Ae", "ß": "ss", "ə": "a", "Ə": "A", "’": "", "'": "", "-": " "}))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", s).split()


def similarity(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0
    if sorted(a) == sorted(b):
        return 1
    if set(a) <= set(b) or set(b) <= set(a):
        return .95
    if a[-1] == b[-1] and a[0][0] == b[0][0]:
        return .9
    return .98 * difflib.SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(b))).ratio()


def match_names(left, right, floor=.78):
    """One-to-one matching of two name lists, best pairs first."""
    pairs = sorted(((similarity(a, b), i, j) for i, a in enumerate(left) for j, b in enumerate(right)), reverse=True)
    out, used = {}, set()
    for s, i, j in pairs:
        if s < floor:
            break
        if i not in out and j not in used:
            out[i] = j
            used.add(j)
    return out


def return_date(text):
    """Turn wording such as 'Early January 2027' into a date; None when no date is given."""
    m = re.match(r"(Early|Mid|Late) (\w+) (\d{4})", text or "")
    if m:
        return dt.date(int(m[3]), MONTHS[m[2]], {"Early": 7, "Mid": 15, "Late": 25}[m[1]])
    if re.search("out for season", text or "", re.I):
        return dt.date(2027, 7, 1)
    if re.search("back in training|day to day", text or "", re.I):
        return AS_OF + dt.timedelta(days=4)
    if re.search("1-2 weeks", text or ""):
        return AS_OF + dt.timedelta(days=11)
    if re.search("doubtful", text or "", re.I):
        return AS_OF + dt.timedelta(days=7)
    return None


def p_out(back, matchday):
    """Estimated chance of missing a match, given the expected return date.
    50% when the match is 3 days after the expected return, 12% when it is 15 days after."""
    if back is None:
        return .5
    return 1 / (1 + math.exp(((matchday - back).days - 3) / 6))


def soccernews():
    page = (CACHE / "soccernews.html").read_text()
    body = page[page.index('id="sn-injury-tbody"'):]
    rows = []
    for r in re.findall(r"<tr data-player.*?</tr>", body[:body.index("</tbody>")], re.S):
        cells = [html.unescape(x) for x in re.findall(r'class="sn-cell-main"[^>]*>(.*?)<', r)]
        club = html.unescape(re.search(r'data-club-name="([^"]*)"', r)[1])
        rows.append({"team": NEWS_TEAM.get(club, club), "player": html.unescape(re.search(r'sn-player-name">(.*?)<', r)[1]),
                     "injury": cells[0], "since": cells[1], "return": cells[2]})
    return rows


teams = {p.stem: load(f"teams/{p.name}") for p in (CACHE / "teams").glob("*.json")}
matches = sorted((load(f"matches/{p.name}") for p in (CACHE / "matches").glob("*.json")), key=lambda m: m["date"])
injury_names = load("injury_names.json")
news = soccernews()


def manual(name):
    """Sheets typed in by hand, read from data/UCL_Data.xlsx."""
    return [{k: "" if v != v or v is None else str(v) for k, v in r.items()} for r in workbook.table(name).to_dict("records")]


bans, dropped = manual("ucl_suspensions"), manual("uefa_list_changes")
reports = [r for r in manual("injury_reports") if (AS_OF - dt.date.fromisoformat(r["as_of"])).days <= REPORT_DAYS]
uefa = collections.defaultdict(list)
for p in load("uefa_fantasy.json")["data"]["value"]["playerList"]:
    if similarity(p["latinName"], p["pFName"]) < .4 and p["pFName"].isascii():
        p["latinName"] = p["pFName"]         # the feed gives one Villarreal player another player's name
    p["latinName"] = ALIAS.get(p["latinName"], p["latinName"])
    uefa[UEFA_TEAM.get(p["tName"], p["tName"])].append(p)
for club, listed in uefa.items():            # a few players appear twice, once as "not in squad"
    active = {" ".join(norm(p["latinName"])) for p in listed if p["pStatus"] != "NIS"}
    uefa[club] = [p for p in listed if p["pStatus"] != "NIS" or " ".join(norm(p["latinName"])) not in active]

stats = collections.defaultdict(dict)      # (team id, player id) -> league totals
for p in (CACHE / "stats").glob("*.json"):
    top = json.loads(p.read_text())["TopLists"][0]
    kind = re.search(r"_season_\d+_(.*)", p.stem)[1]
    for r in top["StatList"]:
        stats[str(r["TeamId"]), str(r["ParticiantId"])][kind] = r["StatValue"]


def played_minutes(player, minutes, started):
    if str(player["id"]) in minutes:
        return minutes[str(player["id"])]
    ev = {e["type"]: e["time"] for e in player.get("performance", {}).get("substitutionEvents") or []}
    if started:
        return min(90, ev.get("subOut", 90))
    return max(1, 90 - ev["subIn"]) if "subIn" in ev else 0


fixtures = {str(f["id"]): f for t in teams.values() for f in t["fixtures"]}
ucl_dates = sorted({m["date"][:10] for m in matches if m["league"] == UCL})
matchday, md, prev = {}, 0, None
for d in ucl_dates:
    day = dt.date.fromisoformat(d)
    if prev is None or (day - prev).days > 4:
        md += 1
    matchday[d], prev = md, day

lineup_rows, squads, appearances = [], [], collections.defaultdict(list)
for m in matches:
    if not m["lineup"]:
        continue
    for side, other in (("homeTeam", "awayTeam"), ("awayTeam", "homeTeam")):
        L = m["lineup"][side]
        tid = str(L["id"])
        if tid not in teams:
            continue
        seen = [(p, True) for p in L.get("starters") or []] + [(p, False) for p in L.get("subs") or []]
        appearances[tid].append({"m": m, "L": L, "players": {str(p["id"]): (p, s, played_minutes(p, m["minutes"], s)) for p, s in seen}})
        if m["league"] == UCL:
            opp = m["lineup"][other]["name"]
            base = [matchday[m["date"][:10]], m["date"][:10], RENAME.get(L["name"], L["name"]), RENAME.get(opp, opp),
                    "H" if side == "homeTeam" else "A", L.get("formation"), (L.get("coach") or {}).get("name")]
            for p, s in seen:
                lineup_rows.append(base + [p["name"], USUAL.get(p.get("usualPlayingPositionId"), ""), "started" if s else "bench",
                                           played_minutes(p, m["minutes"], s), round((p.get("marketValue") or 0) / 1e6, 2) or ""])
            for p in L.get("unavailable") or []:
                u = p.get("unavailability") or {}
                lineup_rows.append(base + [p["name"], USUAL.get(p.get("usualPlayingPositionId"), ""), "unavailable: " + (u.get("type") or "?"),
                                           0, round((p.get("marketValue") or 0) / 1e6, 2) or ""])

columns = ["team", "player", "position", "in_strongest_xi", "status", "detail", "expected_return", "out_md7", "out_md8", "minutes_share",
           "minutes_basis", "league_minutes", "ucl_minutes", "ucl_starts", "goals", "assists", "ucl_yellows", "league_rating", "market_value_eur_m",
           "uefa_registered", "last_played", "strength_score", "source_url", "as_of"]
rows, coach_rows, notes = [], [], []
for tid, t in teams.items():
    team = RENAME.get(t["name"], t["name"])
    url = f"https://www.fotmob.com/teams/{tid}/squad"
    apps = appearances[tid]
    lg = str((t["stats"] or {}).get("primaryLeagueId"))
    players = {}
    for g in (t["squad"] or {}).get("squad") or []:
        if g["title"] in GROUP:
            for p in g["members"]:
                players[str(p["id"])] = {"name": p["name"], "position": GROUP[g["title"]], "value": p.get("transferValue"), "injury": p.get("injury")}
    covered = bool(players)
    if not covered:                          # no squad page for this club: use its line-ups
        for a in apps:
            for pid, (p, s, mins) in a["players"].items():
                players[pid] = {"name": p["name"], "position": USUAL.get(p.get("usualPlayingPositionId"), "MID"),
                                "value": p.get("marketValue"), "injury": None}
    ids, feed = list(players), uefa[team]
    link = match_names([players[i]["name"] for i in ids], [p["latinName"] for p in feed])
    alt = {i: feed[j] for i, j in link.items()}
    matched = set(link.values())
    for k, i in enumerate(ids):
        players[i]["uefa"] = alt.get(k)
    benched = {pid: p for a in apps for pid, (p, _, _) in a["players"].items() if pid not in players}
    spare = list(benched)
    late = [j for j, p in enumerate(feed) if j not in matched and p["pStatus"] != "NIS" and (p["minsPlyd"] or not covered)]
    found = match_names([feed[j]["latinName"] for j in late], [benched[k]["name"] for k in spare])
    for n, j in enumerate(late):             # registered players missing from the squad page
        p = feed[j]
        extra = benched[spare[found[n]]] if n in found else {}
        players[str(extra.get("id") or "u" + p["id"])] = {"name": extra.get("name") or p["pFName"], "position": SKILL[p["skill"]],
                                                          "value": extra.get("marketValue"), "injury": None, "uefa": p}
        if covered:
            notes.append(f"{team}: {p['latinName']} ({p['minsPlyd']} UCL minutes) added from the UEFA list")
    if not covered:
        players = {i: p for i, p in players.items() if p["uefa"] and p["uefa"]["pStatus"] != "NIS"}

    def names(kind):
        rowsets = [r for r in kind if r["team"] == team]
        keys = list(players)
        res = match_names([players[k]["name"] for k in keys], [r["player"] for r in rowsets], .85)
        if len(res) < len(rowsets):
            notes.extend(f"{team}: no squad match for {r['player']}" for j, r in enumerate(rowsets) if j not in res.values())
        return {keys[i]: rowsets[j] for i, j in res.items()}
    hurt, banned, removed, reported = names(news), names(bans), names(dropped), names(reports)

    league_games = sum(c["win"] + c["draw"] + c["loss"] for c in t["overview"]["coachHistory"] or []
                       if c["season"] in ("2026/2027", "2026") and str(c["leagueId"]) == lg)
    has_minutes = any("mins_played" in v for (tt, _), v in stats.items() if tt == tid)
    if has_minutes:
        league_games = max(league_games, math.ceil(max(v.get("mins_played", 0) for (tt, _), v in stats.items() if tt == tid) / 90))
    ucl_games = sum(a["m"]["league"] == UCL for a in apps)
    values = sorted(p["value"] or 0 for p in players.values())
    main_apps = [a for a in apps if str(a["m"]["league"]) in (lg, str(UCL))]

    for pid, p in players.items():
        s, u = stats.get((tid, pid), {}), p["uefa"] or {}
        squad_in = [a["players"][pid] for a in main_apps if pid in a["players"]]
        starts = sum(x[1] for x in squad_in)
        pct = np.searchsorted(values, p["value"] or 0, side="right") / len(values)
        ucl_line = [a["players"][pid] for a in apps if a["m"]["league"] == UCL and pid in a["players"]]
        p.update(lm=s.get("mins_played", 0) or 0, um=u.get("minsPlyd") or sum(x[2] for x in ucl_line),
                 ustarts=sum(x[1] for x in ucl_line), registered=bool(u) and u.get("pStatus") != "NIS" and pid not in removed)
        shown = sum(x[2] for x in ucl_line)
        if abs(shown - p["um"]) > 45:
            notes.append(f"{team}: {p['name']} has {shown} UCL minutes in line-ups but {p['um']} at UEFA ({u.get('latinName')})")
        p["any"] = p["lm"] + p["um"] + sum(a["players"][pid][2] for a in apps if pid in a["players"])
        p["score"] = .75 * (starts + 2 * pct) / (len(squad_in) + 2) + .25 * pct
        p["spots"] = [(x[0]["verticalLayout"]["x"], x[0]["verticalLayout"]["y"]) for x in squad_in if x[1] and x[0].get("verticalLayout")]
        p["last"] = max((a["m"]["date"][:10] for a in apps if pid in a["players"] and a["players"][pid][2]), default="")
        p["goals"] = int(s.get("goals", 0) + (u.get("gS") or 0))
        p["assists"] = int(s.get("goal_assist", 0) + (u.get("assist") or 0))
        p["rating"] = s.get("rating", "")

        inj, sn = p["injury"], hurt.get(pid)
        texts = [x for x in ((inj or {}).get("expectedReturn"), (sn or {}).get("return")) if x]
        backs = [b for b in map(return_date, texts) if b]
        p["status"], p["detail"], p["back"], p["out"], p["src"] = "available", "", "", {k: 0.0 for k in MATCHDAYS}, url
        if inj or sn:
            soft = texts and all(re.search("doubtful|day to day|back in training", x, re.I) for x in texts)
            p["status"] = "doubtful" if soft else "out"
            p["detail"] = (sn or {}).get("injury") or injury_names.get(str((inj or {}).get("id")), "Injured")
            p["detail"] += "; " + " / ".join(dict.fromkeys(texts))
            if backs:
                back = backs[0] + (max(backs) - min(backs)) / 2 if len(backs) > 1 and backs[0] == min(backs) else max(backs) - (max(backs) - min(backs)) / 2
                p["back"] = back.isoformat()
            else:
                back = None
            p["out"] = {k: p_out(back, d) for k, d in MATCHDAYS.items()}
            if not inj:
                p["src"] = "https://www.soccernews.com/soccer-stats/uefa-champions-league/injuries-suspensions/"
        elif u.get("pStatus") in ("I", "D", "U") and p["last"] <= max(ucl_dates):
            # UEFA's flag dates from the last matchday, so it only counts when the player has not appeared since
            p["status"], p["detail"] = "doubtful", "Flagged unfit by UEFA Fantasy; no return date found"
            hard = u["pStatus"] == "I"
            p["out"] = {"md7": .35 if hard else .15, "md8": .3 if hard else .1}
            p["src"] = "https://gaming.uefa.com/en/uclfantasy/"
        rep = reported.get(pid)
        if rep:
            p["status"], p["detail"], p["back"], p["src"] = rep["status"], rep["detail"], rep["expected_return"], rep["source_url"]
            p["out"] = {k: float(rep["out_" + k]) for k in MATCHDAYS}
        ban = banned.get(pid)
        if ban:
            p["status"], p["src"] = "suspended", ban["source_url"]
            p["detail"] = "; ".join(x for x in (ban["reason"], p["detail"]) if x)
            p["out"] = {k: 1 - (1 - p["out"][k]) * (1 - float(ban["out_" + k])) for k in MATCHDAYS}
        if not p["registered"]:
            p["out"] = {k: 1.0 for k in MATCHDAYS}
            p["detail"] = "; ".join(x for x in ("Not in the UEFA Champions League squad list", p["detail"]) if x)
            p["status"] = "out"

    # strongest eleven: fill the positions of the club's usual formation
    shapes = collections.Counter(a["L"].get("formation") for a in main_apps if len(a["L"].get("starters") or []) == 11)
    shape = shapes.most_common(1)[0][0]
    ref = [a for a in main_apps if a["L"].get("formation") == shape and len(a["L"]["starters"]) == 11][-1]
    slots = [(x["verticalLayout"]["x"], x["verticalLayout"]["y"]) for x in ref["L"]["starters"]]
    pool = [i for i, p in players.items() if p["registered"] and p["any"] > 0]
    gain = np.zeros((len(pool), 11))
    for a, i in enumerate(pool):
        p = players[i]
        spots = p["spots"] or [CENTRE[p["position"]]]
        for b, s in enumerate(slots):
            gain[a, b] = p["score"] - .7 * np.mean(sorted(math.dist(s, q) for q in spots)[:3])
            if (p["position"] == "GK") != (b == 0):
                gain[a, b] = -9
    xi = {pool[a] for a in linear_sum_assignment(-gain)[0]}

    for pid, p in players.items():
        basis = "league+ucl" if has_minutes else "ucl only"
        share = (p["lm"] + p["um"]) / (90 * (league_games * has_minutes + ucl_games))
        rows.append([team, p["name"], p["position"], int(pid in xi), p["status"], p["detail"], p["back"], round(p["out"]["md7"], 2),
                     round(p["out"]["md8"], 2), round(min(1, share), 3), basis, int(p["lm"]) if has_minutes else "", p["um"], p["ustarts"],
                     p["goals"], p["assists"], (p["uefa"] or {}).get("yC", ""), p["rating"], round(p["value"] / 1e6, 2) if p["value"] else "",
                     int(p["registered"]), p["last"], round(p["score"], 3), p["src"], AS_OF.isoformat()])

    hist = [c for c in t["overview"]["coachHistory"] or [] if c["season"] in ("2026/2027", "2026") and str(c["leagueId"]) == lg]
    done = [f for f in t["fixtures"] if f["status"].get("finished") and str(f["tournament"]["leagueId"]) == lg]
    if hist:
        n = 0
        for c in hist:
            games = c["win"] + c["draw"] + c["loss"]
            first = done[n]["status"]["utcTime"][:10] if n < len(done) else ""
            coach_rows.append([team, c["name"], shape, first, games, c["win"], c["draw"], c["loss"], int(c is hist[-1]), url, AS_OF.isoformat()])
            n += games
    else:
        c = [a["L"]["coach"]["name"] for a in apps if a["L"].get("coach")][-1]
        coach_rows.append([team, c, shape, "", "", "", "", "", 1, url, AS_OF.isoformat()])


def write(name, header, data):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)


order = {"GK": 0, "DEF": 1, "MID": 2, "ATT": 3}
rows.sort(key=lambda r: (r[0], -r[3], order[r[2]], -r[columns.index("strength_score")]))
write("squads_availability.csv", columns, rows)
write("ucl_player_minutes.csv", ["matchday", "date", "team", "opponent", "venue", "formation", "coach", "player", "position", "role", "minutes",
                          "market_value_eur_m"], lineup_rows)
write("coaches.csv", ["team", "coach", "usual_formation", "first_league_match", "league_matches", "wins", "draws", "losses", "current",
                      "source_url", "as_of"], sorted(coach_rows, key=lambda r: (r[0], r[8])))
print(len(rows), "players;", len(lineup_rows), "line-up rows;", len(coach_rows), "coach rows")
print("\n".join(notes))
