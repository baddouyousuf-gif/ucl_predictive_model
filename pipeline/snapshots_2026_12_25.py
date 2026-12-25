"""Figures read by hand from web pages on 2026-12-25. Re-read the pages and save a new dated copy after each round.

Writes ucl_xg_teams.csv, elo_snapshot.csv, market_top8.csv, market_winner.csv, ucl_match_odds_firms.csv, published_forecasts.csv.
"""
import csv
from collect_season import DATA, TEAMS, write

FIX = {"FC Bayern München": "Bayern Munich", "Bayern München": "Bayern Munich", "FC Barcelona": "Barcelona", "Paris Saint Germain": "Paris Saint-Germain",
       "PSG": "Paris Saint-Germain", "Slavia Praha": "Slavia Prague", "Inter": "Inter Milan", "Atlético Madrid": "Atletico Madrid", "Atletico": "Atletico Madrid",
       "Atlético de Madrid": "Atletico Madrid", "Bodø / Glimt": "Bodo/Glimt", "Bodø/Glimt": "Bodo/Glimt", "Bodoe/Glimt": "Bodo/Glimt", "LOSC Lille": "Lille",
       "PSV": "PSV Eindhoven", "LASK Linz": "LASK", "Fenerbahçe": "Fenerbahce", "Dortmund": "Borussia Dortmund", "Leipzig": "RB Leipzig",
       "Stuttgart": "VfB Stuttgart", "Shakhtar": "Shakhtar Donetsk", "Sabah Masazir": "Sabah"}


def rows(text):
    for line in text.strip().splitlines():
        t, *v = [x.strip() for x in line.split("|")]
        t = FIX.get(t, t)
        assert t in TEAMS, t
        yield t, v


XG = """Real Madrid|22|17.8|8.4|12.8
Como|20|12.7|4.7|12.7
FC Bayern München|16|12.9|6.1|12.1
FC Barcelona|20|14.0|7.4|12.1
Manchester City|15|12.0|5.6|12.1
Liverpool|18|13.1|8.7|10.9
Paris Saint Germain|23|16.5|10.6|10.6
Sporting CP|10|11.7|7.8|10.5
Arsenal|11|12.3|8.2|10.2
Aston Villa|13|12.0|8.4|10.1
Borussia Dortmund|10|12.7|9.2|9.9
VfB Stuttgart|7|8.6|7.0|9.6
Fenerbahçe|9|10.5|9.1|9.5
Slavia Praha|10|10.0|8.3|9.3
Real Betis|10|8.1|6.7|9.3
Inter|11|12.4|11.3|9.1
Shakhtar Donetsk|7|7.2|6.2|8.5
Atlético Madrid|7|7.7|7.4|8.4
Roma|12|10.7|9.5|8.2
Bodø / Glimt|5|6.6|7.3|8.0
RB Leipzig|9|10.1|11.0|8.0
Manchester United|11|10.7|10.7|7.9
LOSC Lille|7|6.9|7.7|7.7
Villarreal|13|10.8|12.2|6.8
PSV|5|9.0|12.4|6.8
Lens|9|9.1|13.3|6.7
Porto|9|7.5|10.0|6.6
LASK Linz|12|10.9|12.3|6.4
Club Brugge|12|12.4|16.0|6.3
AEK Athens|8|7.3|11.8|6.2
Napoli|10|7.7|13.5|5.9
Feyenoord|6|5.7|9.3|5.7
Viking|12|8.0|13.3|5.6
Galatasaray|12|6.1|11.2|5.3
Sabah|7|7.8|21.1|2.9
Slovan Bratislava|1|3.1|18.7|1.9"""

ELO = """Barcelona|2183
Arsenal|2168
PSG|2138
Real Madrid|2135
Bayern Munich|2132
Manchester City|2121
Liverpool|2064
Inter Milan|2056
Aston Villa|2037
Atletico Madrid|2020
Borussia Dortmund|2010
Porto|1987
Roma|1980
Como|1975
Sporting CP|1974
Club Brugge|1958
Real Betis|1946
Villarreal|1941
RB Leipzig|1938
Manchester United|1934
Napoli|1928
Galatasaray|1927
Bodo/Glimt|1917
PSV Eindhoven|1910
Fenerbahçe|1906
Stuttgart|1902
Lens|1896
Lille|1880
Slavia Prague|1871
Viking|1862
AEK Athens|1822"""

POLYMARKET = """Real Madrid|99
Barcelona|98
Paris Saint-Germain|84
Liverpool|79
Arsenal|78
Borussia Dortmund|77
Como|54
Manchester City|54
Real Betis|33
Aston Villa|31
Inter Milan|25
Porto|18"""

KALSHI = """Barcelona|100
Real Madrid|100
PSG|99
Liverpool|84
Arsenal|82
Dortmund|73
Manchester City|56
Como|53
Aston Villa|35
Real Betis|34
Inter|27
Porto|18
Bayern Munich|16
Club Brugge|11
Sporting CP|8
Galatasaray|8
Atletico|7
Villarreal|7
Napoli|5
Slavia Prague|5
AEK Athens|5
Shakhtar|5
Fenerbahçe|5
Feyenoord|5
Sabah Masazir|5
Slovan Bratislava|5
Manchester United|4
Bodoe/Glimt|4
Roma|4
LASK|4
Leipzig|4
Lens|4
Viking|4
Stuttgart|3
Lille|3
PSV Eindhoven|3"""

WINNER = """Barcelona|3/1
Real Madrid|4/1
PSG|4/1
Arsenal|11/2
Bayern Munich|9/1
Manchester City|12/1
Liverpool|14/1
Inter|40/1
Atlético Madrid|40/1
Como|50/1
Manchester United|66/1
Aston Villa|66/1"""

# best price per outcome among bet365, FanDuel and DraftKings, American odds
BEST_US = """Bodo/Glimt|Atletico Madrid|+250 bet365|+290 FanDuel|+100 bet365
Galatasaray|Feyenoord|-160 DraftKings|+360 FanDuel|+400 bet365
AEK Athens|Roma|+300 FanDuel|+320 FanDuel|-133 bet365
Aston Villa|Borussia Dortmund|+100 bet365|+270 FanDuel|+250 FanDuel
Inter Milan|Liverpool|+130 bet365|+290 FanDuel|+175 bet365
Lille|Slovan Bratislava|-699 bet365|+750 FanDuel|+1500 DraftKings
Porto|Slavia Prague|-185 DraftKings|+360 FanDuel|+425 bet365
Real Madrid|LASK|-900 DraftKings|+1000 bet365|+1400 bet365
VfB Stuttgart|Club Brugge|-110 DraftKings|+320 FanDuel|+250 bet365
Fenerbahce|Villarreal|+135 bet365|+260 DraftKings|+190 FanDuel
Sabah|Napoli|+600 FanDuel|+450 FanDuel|-263 bet365
Como|Paris Saint-Germain|+240 FanDuel|+270 DraftKings|+110 bet365
RB Leipzig|Shakhtar Donetsk|-188 bet365|+400 FanDuel|+480 FanDuel
Lens|Manchester City|+550 FanDuel|+450 FanDuel|-250 bet365
Manchester United|Bayern Munich|+220 FanDuel|+300 FanDuel|+100 FanDuel
Real Betis|Arsenal|+320 FanDuel|+280 FanDuel|-125 bet365
Sporting CP|Barcelona|+400 FanDuel|+400 bet365|-185 DraftKings
Viking|PSV Eindhoven|+180 FanDuel|+320 bet365|+120 DraftKings"""

# best price per outcome among European firms, decimal odds
BEST_EU = """Bodo/Glimt|Atletico Madrid|3.68 1xBet|4.05 1xBet|2.02 Betsson
Galatasaray|Feyenoord|1.70 1xBet|4.55 Betsson|5.00 bet365
AEK Athens|Roma|4.25 Betsson|4.27 1xBet|1.84 1xBet
Aston Villa|Borussia Dortmund|2.06 1xBet|3.87 1xBet|3.70 1xBet
Inter Milan|Liverpool|2.38 1xBet|4.03 1xBet|2.88 1xBet
Porto|Slavia Prague|1.59 1xBet|4.73 1xBet|5.85 Betsson
Lille|Slovan Bratislava|1.14 1xBet|10.30 1xBet|23.00 Betsson
Real Madrid|LASK|1.13 1xBet|12.20 1xBet|21.00 Betsson
VfB Stuttgart|Club Brugge|1.98 Betsson|4.16 1xBet|3.70 1xBet
Fenerbahce|Villarreal|2.42 1xBet|3.70 1xBet|3.02 1xBet
Sabah|Napoli|7.90 Betsson|5.70 Betsson|1.42 1xBet
Como|Paris Saint-Germain|3.37 1xBet|3.89 1xBet|2.17 1xBet
Manchester United|Bayern Munich|3.30 Betsson|4.31 1xBet|2.08 1xBet
RB Leipzig|Shakhtar Donetsk|1.53 bet365|5.14 1xBet|5.96 1xBet
Lens|Manchester City|7.50 Betsson|5.65 1xBet|1.42 1xBet
Real Betis|Arsenal|4.52 1xBet|4.05 1xBet|1.85 Betsson
Sporting CP|Barcelona|5.25 Betsson|5.02 1xBet|1.62 1xBet
Viking|PSV Eindhoven|2.90 1xBet|4.36 1xBet|2.27 1xBet"""

# team | projected points | top 24 % | top 8 % ("" = page shows a dash)
STATSULTRA = """Real Madrid|23|100|100
Barcelona|20|100|>99
PSG|18|100|98
Dortmund|16|100|78
Liverpool|16|100|79
Arsenal|16|100|75
Real Betis|15|100|41
Como|15|100|54
Manchester City|14|100|52
Aston Villa|14|100|31
Inter|13|99|30
Porto|13|95|19
Galatasaray|13|99|6
Sporting CP|12|100|6
Club Brugge|12|89|10
Villarreal|12|84|7
Atlético Madrid|12|89|3
Bayern München|12|88|8
RB Leipzig|12|89|
Napoli|11|87|
Fenerbahçe|11|69|3
Manchester United|10|65|1
Lille|10|69|
Roma|10|67|
VfB Stuttgart|10|61|
Bodø/Glimt|9|32|
Viking|9|38|
Shakhtar Donetsk|8|24|
PSV|8|24|
LASK|8|22|
Lens|7|4|
Slavia Praha|6|6|
AEK Athens|6|3|
Feyenoord|4|<1|
Sabah|4||
Slovan Bratislava|1||"""

OPTA = """Real Madrid|22.63
Barcelona|18.84
PSG|17.86
Borussia Dortmund|16.15
Arsenal|15.40
Liverpool|15.31
Como|14.84
Real Betis|14.57
Manchester City|13.85
Aston Villa|12.97
Inter Milan|12.80
Sporting CP|12.76
Galatasaray|12.46
Porto|12.41
Club Brugge|12.06
Bayern Munich|11.94
Villarreal|11.81
Fenerbahçe|11.33
Atlético Madrid|11.28
RB Leipzig|10.62
Napoli|10.35
Lille|10.13
Manchester United|10.11
Roma|9.53"""


def main():
    results = {r["team"]: r for r in csv.DictReader(open(DATA / "ucl_standings.csv", encoding="utf-8"))}
    xg = [{"team": t, "played": 6, "goals": v[0], "xg": v[1], "xga": v[2], "xpts": v[3], "as_of": "2026-12-09",
           "source": "https://statz.ai/competitions/champions-league/xg"} for t, v in rows(XG)]
    if results["Real Madrid"]["played"] == "6":
        for r in xg:
            if r["goals"] != results[r["team"]]["gf"]:
                print("CHECK goals in xG table:", r["team"], r["goals"], "results give", results[r["team"]]["gf"])
    assert len(xg) == 36
    print("xG total for", round(sum(float(r["xg"]) for r in xg), 1), "against", round(sum(float(r["xga"]) for r in xg), 1))
    write("ucl_xg_teams.csv", list(xg[0]), xg)
    write("elo_snapshot.csv", ["team", "elo", "as_of", "source"],
          [{"team": t, "elo": v[0], "as_of": "2026-12-25", "source": "https://www.iddaakolik.com/elo-ratings"} for t, v in rows(ELO)])
    top8 = [{"team": t, "firm": f, "price_pct": v[0], "as_of": "2026-12-25", "source": u} for f, text, u in (
        ("Polymarket", POLYMARKET, "https://offmarket.cx/event/1024891/uefa-champions-league-team-to-finish-top-8-in-league-phase"),
        ("Kalshi", KALSHI, "https://probsee.com/predictions/event/kalshi/kxucltop8-27")) for t, v in rows(text)]
    write("market_top8.csv", list(top8[0]), top8)
    win = []
    for t, v in rows(WINNER):
        a, b = map(int, v[0].split("/"))
        win.append({"team": t, "firm": "bet365", "fractional": v[0], "decimal": 1 + a / b, "as_of": "2026-12-15",
                    "source": "https://www.squawka.com/en/outright-markets/champions-league-outright-odds-qualification/"})
    write("market_winner.csv", list(win[0]), win)
    best = []
    for text, src in ((BEST_US, "https://oddspedia.com/football/europe/champions-league/odds"),
                      (BEST_EU, "https://www.sportytrader.com/en/odds/football/europe/champions-league-8/")):
        for line in text.splitlines():
            h, a, *prices = line.split("|")
            assert {h, a} <= TEAMS
            for outcome, p in zip(("home", "draw", "away"), prices):
                o, firm = p.split(" ", 1)
                if o[0] in "+-":
                    o = round(1 + (int(o) / 100 if int(o) > 0 else 100 / -int(o)), 4)
                best.append({"matchday": 7, "home": h, "away": a, "outcome": outcome, "firm": firm, "decimal": o,
                             "as_of": "2026-12-25", "source": src})
    assert len(best) == 108
    write("ucl_match_odds_firms.csv", list(best[0]), best)
    fc = [{"team": t, "forecaster": "StatsUltra", "proj_points": v[0], "top24_pct": v[1], "top8_pct": v[2], "as_of": "2026-12-25",
           "source": "https://statsultra.com/forecasts/champions-league/"} for t, v in rows(STATSULTRA)]
    fc += [{"team": t, "forecaster": "Opta", "proj_points": v[0], "top24_pct": "", "top8_pct": "", "as_of": "2026-12-10",
            "source": "https://www.si.com/soccer/supercomputer-predicts-champions-league-standings-playoffs-race-dramatic-matchday-6"} for t, v in rows(OPTA)]
    write("published_forecasts.csv", list(fc[0]), fc)


if __name__ == "__main__":
    main()
