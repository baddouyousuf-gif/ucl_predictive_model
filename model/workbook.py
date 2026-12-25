"""
Every number the model uses comes from data/UCL_Data.xlsx. This file reads its sheets.

  table(name)   one sheet, dates as YYYY-MM-DD text
  settings()    the Settings sheet
  matches()     every match since 2008: match_history + this season's league and European sheets
  ids()         club name used this season -> club name used in match_history
  shots()       shots on target per match
"""
from functools import lru_cache
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "data/UCL_Data.xlsx"
COUNTRY = {"Austrian Bundesliga": "austria", "Azerbaijan Premier League": "azerbaijan", "Belgian Pro League": "belgium",
           "Bundesliga": "germany", "Czech First League": "czech-republic", "Eliteserien": "norway", "Eredivisie": "netherlands",
           "LaLiga": "spain", "Ligue 1": "france", "Premier League": "england", "Primeira Liga": "portugal", "Serie A": "italy",
           "Slovak First League": "slovakia", "Super League Greece": "greece", "Super Lig": "turkey", "Ukrainian Premier League": "ukraine"}
SHOT_LEAGUES = {"england", "spain", "germany", "italy", "france", "portugal", "netherlands", "belgium", "turkey", "greece"}


@lru_cache(None)
def _read(name):
    d = pd.read_excel(BOOK, sheet_name=name, engine="calamine")
    d = d.dropna(how="all").reset_index(drop=True)
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]): d[c] = d[c].dt.strftime("%Y-%m-%d")
        elif "date" in str(c) or c == "as_of": d[c] = d[c].map(lambda x: x if pd.isna(x) else str(x)[:10])
    return d


def table(name): return _read(name).copy()
def settings(): return dict(zip(*[_read("Settings")[c] for c in ("setting", "value")]))


@lru_cache(None)
def names():
    """(where, country, name) -> club. A blank club means the club has no history and its games are left out."""
    n = _read("club_names"); club = [x if isinstance(x, str) else None for x in n.club]
    league = {(c, x): i for w, c, x, i in zip(n["where"], n.country, n.name, club) if w == "league"}
    europe = {x: (c, i) for w, c, x, i in zip(n["where"], n.country, n.name, club) if w == "europe"}
    return league, europe


def ids(): return {n: i for n, (c, i) in names()[1].items() if i}


def check_names(d, e):
    league, europe = names()
    miss = {(c, x) for c, h, a in zip(d.country, d.home, d.away) for x in (h, a) if (c, x) not in league}
    miss |= {("europe", x) for x in set(e.home) | set(e.away) if x not in europe}
    if miss: raise SystemExit(f"Add these clubs to the club_names sheet: {sorted(miss)}")


def season():
    """This season's games. A league game with no date gets the day its page was read, so no test sees it early."""
    d = table("domestic_results"); d = d[d.home_goals.notna()].reset_index(drop=True); d["country"] = d.competition.map(COUNTRY); dated = d.date.notna()
    if d.country.isna().any(): raise SystemExit(f"Unknown league: {set(d.competition[d.country.isna()])}")
    d["date"] = pd.to_datetime(d.date.fillna(d.source.str.extract(r"updated (\d{4}-\d\d-\d\d)")[0]))
    if d.date.isna().any(): raise SystemExit("A row in domestic_results has no date")
    e = table("european_results"); e = e[(e.decided_in == "90 min") & e.home_goals.notna()]
    check_names(d, e); league, europe = names()
    dom = pd.DataFrame(dict(date=d.date, comp="LEAGUE", hc=d.country, ac=d.country, home=[league[k] for k in zip(d.country, d.home)],
                            away=[league[k] for k in zip(d.country, d.away)], hg=d.home_goals, ag=d.away_goals, stage="", home_sot=d.home_sot, away_sot=d.away_sot))
    dom.loc[~(dom.hc.isin(SHOT_LEAGUES) & dated), ["home_sot", "away_sot"]] = np.nan
    e = e[[bool(europe[h][1] and europe[a][1]) for h, a in zip(e.home, e.away)]]; k = e.competition
    comp = np.where(k.str.contains("Conference"), "UECL", np.where(k.str.contains("Europa"), "UEL", np.where(k.str.contains("Super"), "USC", "UCL")))
    eu = pd.DataFrame(dict(date=pd.to_datetime(e.date), comp=comp, hc=[europe[x][0] for x in e.home], ac=[europe[x][0] for x in e.away],
                           home=[europe[x][1] for x in e.home], away=[europe[x][1] for x in e.away], hg=e.home_goals, ag=e.away_goals,
                           stage=np.where(k.str.contains("qual"), "qualifying", "League phase")))
    return pd.concat([dom, eu], ignore_index=True)


def drop_repeats(d):
    """The same fixture can sit in two sources, sometimes a day apart. Keep one, preferring rows that name the stage."""
    d = d.assign(pri=d.stage.eq("").astype(int)).sort_values(["home", "away", "date", "pri"], kind="stable")
    same = (d.home == d.home.shift()) & (d.away == d.away.shift()) & ((d.date - d.date.shift()).dt.days <= 2)
    return d[~same & (d.home != d.away)].drop(columns="pri")


@lru_cache(None)
def _matches():
    h = pd.read_excel(BOOK, sheet_name="match_history", engine="calamine").dropna(how="all")
    h = h.rename(columns=dict(competition="comp", home_country="hc", away_country="ac", home_goals="hg", away_goals="ag"))
    h["date"] = pd.to_datetime(h.date); h["stage"] = h.stage.fillna(""); s = season()
    d = drop_repeats(pd.concat([h, s], ignore_index=True)); d["euro"] = d.comp.ne("LEAGUE")
    d["neutral"] = d.stage.str.contains(r"(?:^|, )Final$", regex=True) | d.comp.eq("USC")
    d[["hg", "ag"]] = d[["hg", "ag"]].astype(int)
    return d.sort_values(["date", "home"], kind="stable").reset_index(drop=True)


def matches(): return _matches().drop(columns=["home_sot", "away_sot"])


def shots():
    d = _matches().dropna(subset=["home_sot", "away_sot"])
    return {(r.date, r.home, r.away): (r.home_sot, r.away_sot) for r in d.itertuples()}
