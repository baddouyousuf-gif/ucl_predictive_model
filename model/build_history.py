"""
Step 1. Build one clean match table for European club football, 2008 to today.

Sources (all public, cloned from GitHub into --raw):
  schochastics/football-data            every European top division + UEFA cups, to Sep 2025
  xgabora/club-football-match-data      11 main leagues with odds, to Sep 2026
  openfootball/*                        leagues and UEFA cups, 2025-26 and 2026-27
This season's league and European results have their own sheets, so games already there are left out of match_history.

Club names differ between sources. Names are joined by evidence, not by spelling: two names are
the same club if they keep playing on the same dates with the same scores.

Needed once only: it fills the match_history and club_names sheets of data/UCL_Data.xlsx (pipeline/to_excel.py --history).
Output: cache/match_history.parquet, cache/club_names.csv
"""
import argparse, glob, json, os, re
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np, pandas as pd
from rapidfuzz import fuzz, process
from unidecode import unidecode
from workbook import COUNTRY as COMP_C, drop_repeats

ROOT = Path(__file__).resolve().parent.parent
START = "2008-07-01"
MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
CODE = dict(ENG="england", ESP="spain", GER="germany", ITA="italy", FRA="france", MCO="france", POR="portugal",
            NED="netherlands", BEL="belgium", TUR="turkey", GRE="greece", AUT="austria", SUI="switzerland",
            LIE="switzerland", SCO="scotland", UKR="ukraine", CZE="czech-republic", SVK="slovakia", CRO="croatia",
            SRB="serbia", NOR="norway", SWE="sweden", DEN="denmark", POL="poland", RUS="russia", ROU="romania",
            BUL="bulgaria", HUN="hungary", CYP="cyprus", ISR="israel", AZE="azerbaijan", KAZ="kazakhstan",
            BLR="belarus", SVN="slovenia", FIN="finland", IRL="ireland-republic", BIH="bosnia-herzegovina",
            ARM="armenia", MDA="moldova", ISL="iceland", GEO="georgia", MKD="north-macedonia", KOS="kosovo",
            LUX="luxembourg", LTU="lithuania", LVA="latvia", EST="estonia", FRO="faroe-islands", ALB="albania",
            MNE="montenegro", NIR="northern-ireland", WAL="wales", MLT="malta", GIB="gibraltar", AND="andorra",
            SMR="san-marino")
DIV = dict(E0="england", SP1="spain", D1="germany", I1="italy", F1="france", P1="portugal", N1="netherlands",
           B1="belgium", T1="turkey", G1="greece", SC0="scotland")
OF_DIR = {"england/20*/1-premierleague.txt": "england", "espana/20*/1-liga.txt": "spain",
          "deutschland/20*/1-bundesliga.txt": "germany", "italy/20*/1-seriea.txt": "italy",
          "austria/20*/1-bundesliga.txt": "austria"}
OF_EU = {"macedonia-fyr": "north-macedonia", "ireland": "ireland-republic"}

DRE = re.compile(r"^\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\w{3}) (\d+)(?: (\d{4}))?\s*$")
MRE = re.compile(r"^\s*(?:\d\d[:.]\d\d\s+)?(\S.*?)\s+v\s+(\S.*?)\s{2,}(\d+-\d+.*)$")
MRE_EU = re.compile(r"^\s*(?:\d\d[:.]\d\d\s+)?(\S.*?) \((\w{3})\)\s+v\s+(\S.*?) \((\w{3})\)\s+(\d+-\d+.*)$")


# Names that evidence and spelling cannot settle
ALIAS = {"Slavia Prague": "Slavia Praha (Czech Republic)", "Sparta Prague": "Sparta Praha (Czech Republic)",
         "Hamarkameratene": "HamKam (Norway)", "WSG Swarovski Tirol": "WSG Tirol (Austria)", "Austria Vienna": "Austria Wien (Austria)",
         "DAC Dunajská Streda": "DAC 1904 (Slovakia)", "Dunajska Streda": "DAC 1904 (Slovakia)", "Heart of Midlothian": "Hearts (Scotland)",
         "Red Star Belgrade": "Crvena zvezda (Serbia)", "PAE Olympiakos SFP": "Olympiakos Piraeus (Greece)",
         "HB Torshavn": "HB (Faroe Islands)", "KI Klaksvik": "KÍ (Faroe Islands)", "Paksi SE": "Paks (Hungary)",
         "Rigas Futbola Skola": "Rīgas FS (Latvia)", "HJK Helsinki": "HJK (Finland)", "Paide Linnameeskond": "Paide (Estonia)",
         "NSI Runavik": "NSÍ (Faroe Islands)", "BATE Borisov": "BATE (Belarus)", "FC Levadia Tallinn": "FCI Levadia (Estonia)",
         "KuPS Kuopio": "KuPS (Finland)", "Coventry City FC": "Coventry (England)", "Coventry City": "Coventry (England)",
         "Derry City": "Derry City (Northern Ireland)", "Real Racing Club de Santander": "Racing Santander (Spain)",
         "Académico de Viseu FC": "Academico Viseu (Portugal)", "FC Vaduz": "Vaduz (Liechtenstein)"}


def score90(r):
    """Score after 90 minutes, whatever extra time and penalties followed."""
    if "pen" in r or "a.e.t" in r:
        m = re.search(r"\((\d+)-(\d+)", r)
        return (int(m[1]), int(m[2])) if m else None
    m = re.match(r"(\d+)-(\d+)", r)
    return int(m[1]), int(m[2])


def parse_openfootball(path, euro):
    rows, date, last = [], None, None
    year = int(re.search(r"/(20\d\d)(?:-\d\d)?[/_]", str(path))[1])
    stage = ""
    for ln in open(path, encoding="utf8"):
        ln = ln.rstrip("\n")
        if ln[:1] == "▪":
            stage = ln[1:].strip(); continue
        if not ln.strip() or ln[0] in "=#":
            continue
        m = DRE.match(ln)
        if m:
            mo, dd = MON[m[1]], int(m[2])
            if m[3]:
                year = int(m[3])
            elif last and mo < last - 6:
                year += 1
            elif last and mo > last + 6:       # a round listed out of order across New Year
                year -= 1
            last = mo
            date = f"{year}-{mo:02d}-{dd:02d}"
            continue
        if "awarded" in ln or "cancelled" in ln or "abandoned" in ln:
            continue
        m = (MRE_EU if euro else MRE).match(ln)
        if not m or date is None:
            continue
        s = score90(m[m.lastindex])
        if s is None:
            continue
        if euro:
            rows.append((date, m[1], CODE[m[2]], m[3], CODE[m[4]], *s, stage))
        else:
            rows.append((date, m[1], None, m[2], None, *s, stage))
    return rows


def load_base(raw):
    g = pd.read_parquet(raw / "schochastics/football-data/data/results/games.parquet")
    g["date"] = pd.to_datetime(g.date)
    g = g[(g.date >= START) & (g.home_continent == "Europe") & (g.away_continent == "Europe") & (g.full_time == "F")]
    g = g.drop_duplicates(["date", "home_ident", "away_ident"])
    for c in ("home_country", "away_country"): g[c] = g[c].replace("macedonia-fyr", "north-macedonia")
    comp = g.competition.map({"UEFA CL": "UCL", "UEFA EL": "UEL", "UEFA CONF L": "UECL", "UEFA ITC": "UIC",
                              "UEFA SC": "USC"}).fillna("LEAGUE")
    one = {"Sunderland Afc (England)": "Sunderland (England)",          # the source gives these clubs two names
           "Dukla Banska Bystrica (Slovakia)": "Dukla Banská Bystrica (Slovakia)"}
    return pd.DataFrame(dict(date=g.date, comp=comp, hc=g.home_country, ac=g.away_country, home=g.home_ident.replace(one),
                             away=g.away_ident.replace(one), hg=g.gh.astype(int), ag=g.ga.astype(int), stage=""))


def load_xg(raw):
    m = pd.read_csv(raw / "xgabora/club-football-match-data-2000-2025/data/Matches.csv", low_memory=False)
    m = m[m.Division.isin(DIV) & (m.MatchDate >= "2018-07-01")].dropna(subset=["FTHome", "FTAway"])
    c = m.Division.map(DIV)
    return pd.DataFrame(dict(date=pd.to_datetime(m.MatchDate), comp="LEAGUE", hc=c, ac=c, home=m.HomeTeam,
                             away=m.AwayTeam, hg=m.FTHome.astype(int), ag=m.FTAway.astype(int), stage=""))


def load_of(raw):
    out = []
    files = [(f, c) for pat, c in OF_DIR.items() for f in glob.glob(str(raw / "openfootball" / pat))]
    for f in glob.glob(str(raw / "openfootball/europe/*/20*1.txt")):
        d = f.split("/")[-2]
        files.append((f, OF_EU.get(d, d)))
    for f, c in files:
        if int(re.search(r"(20\d\d)", os.path.basename(f) if "europe/" in f else f.split("/")[-2])[1]) < 2018:
            continue
        for r in parse_openfootball(f, False):
            out.append((r[0], "LEAGUE", c, c, r[1], r[3], r[5], r[6], ""))
    lab = dict(cl="UCL", clq="UCL", el="UEL", elq="UEL", conf="UECL", confq="UECL")
    for f in glob.glob(str(raw / "openfootball/champions-league/20*/*.txt")):
        k = os.path.basename(f)[:-4]
        for r in parse_openfootball(f, True):
            out.append((r[0], lab[k], r[2], r[4], r[1], r[3], r[5], r[6], r[7] if k in ("cl", "el", "conf") else "qualifying"))
    d = pd.DataFrame(out, columns="date comp hc ac home away hg ag stage".split())
    d["date"] = pd.to_datetime(d.date)
    return d


def load_season(data, base):
    """This season's results from ../data. Undated games get the day the page was read, so tests never see them early."""
    d = pd.read_csv(data / "domestic_results.csv")
    stamp = d.source.str.extract(r"updated (\d{4}-\d\d-\d\d)")[0]
    c = d.competition.map(COMP_C); assert c.notna().all()
    dom = pd.DataFrame(dict(date=pd.to_datetime(d.date.fillna(stamp)), comp="LEAGUE", hc=c, ac=c, home=d.home, away=d.away,
                            hg=d.home_goals, ag=d.away_goals, stage="")); assert dom.date.notna().all()
    m, review = link_names(dom, base, "season")
    dom["home"] = [m[k] for k in zip(dom.hc, dom.home)]; dom["away"] = [m[k] for k in zip(dom.ac, dom.away)]
    e = pd.read_csv(data / "european_results.csv"); e = e[e.decided_in == "90 min"]
    # European files carry no country: use this season's league names, then the closest club name in Europe
    byname = defaultdict(set)
    for (cc, n), i in m.items(): byname[n].add((cc, i))
    last = base[base.date >= "2022-07-01"]; pool = {}
    for r in last.itertuples(index=False): pool[r.home] = r.hc; pool[r.away] = r.ac
    keys = list(pool); normed = [norm(k) for k in keys]; look = {}
    for n in sorted(set(e.home) | set(e.away)):
        if len(byname[n]) == 1: look[n] = next(iter(byname[n])); continue
        if n in ALIAS: look[n] = (pool[ALIAS[n]], ALIAS[n]); continue
        sc = [(fuzz.ratio(norm(n), k) + fuzz.token_set_ratio(norm(n), k)) / 2 for k in normed]; j = int(np.argmax(sc))
        look[n] = (pool[keys[j]], keys[j]) if sc[j] >= 78 else None
        review.append(("season-euro", "", n, 0, keys[j], round(sc[j]), 0, 0, look[n] is not None))
    e = e[e.home.map(look).notna() & e.away.map(look).notna()]
    k = e.competition
    comp = np.where(k.str.contains("Conference"), "UECL", np.where(k.str.contains("Europa"), "UEL", np.where(k.str.contains("Super"), "USC", "UCL")))
    eu = pd.DataFrame(dict(date=pd.to_datetime(e.date), comp=comp, hc=[look[x][0] for x in e.home], ac=[look[x][0] for x in e.away],
                           home=[look[x][1] for x in e.home], away=[look[x][1] for x in e.away], hg=e.home_goals, ag=e.away_goals,
                           stage=np.where(k.str.contains("qual"), "qualifying", "League phase")))
    return pd.concat([dom, eu], ignore_index=True), review, m, look


STOP = r"\b(fc|cf|sc|ac|as|sk|fk|bsc|kv|afc|rc|ssc|if|ff|cd|sv|nk|club|calcio|osc|bk|kf|mfk|pfc|us)\b"
def norm(x):
    x = re.sub(r"\(.*?\)|[^a-z0-9 ]", " ", unidecode(x).lower())
    return " ".join(re.sub(STOP, " ", x).split()) or x


def link_names(src, base, label):
    """Map (country, name) in src to base identifiers using shared date+score+opponent evidence."""
    idx = defaultdict(list)
    for r in base.itertuples(index=False):
        idx[(r.date, r.hg, r.ag, r.hc, r.ac)].append((r.home, r.away))
    votes, seen = defaultdict(Counter), Counter()
    for r in src.itertuples(index=False):
        for dd in (0, 1, -1):
            c = idx.get((r.date + pd.Timedelta(days=dd), r.hg, r.ag, r.hc, r.ac), [])
            for h, a in c:
                votes[(r.hc, r.home)][h] += 1 / len(c)
                votes[(r.ac, r.away)][a] += 1 / len(c)
    pool = defaultdict(set)
    for r in base.itertuples(index=False):
        pool[r.hc].add(r.home); pool[r.ac].add(r.away)
    keys = Counter(zip(src.hc, src.home)) + Counter(zip(src.ac, src.away))
    out, review = {}, []
    for (c, n), k in keys.items():
        v = votes[(c, n)]
        cand = {}
        tot = sum(v.values()) or 1
        for p in sorted(pool[c]):
            cand[p] = 0.6 * fuzz.WRatio(norm(n), norm(p)) / 100 + 1.0 * v[p] / max(tot, 3)
        if n in ALIAS:
            out[(c, n)] = ALIAS[n]; continue
        best = max(cand, key=cand.get) if cand else None
        name_sim = fuzz.WRatio(norm(n), norm(best)) if best else 0
        share = v[best] / tot if best else 0
        ok = best and ((share > .8 and v[best] >= 2) or (share > .45 and v[best] >= 5) or (share > .25 and v[best] >= 2 and name_sim > 60) or name_sim >= 88)
        out[(c, n)] = best if ok else f"{n} ({c.title()})"
        review.append((label, c, n, k, out[(c, n)], round(share, 2), round(v[best], 1) if best else 0, round(name_sim), bool(ok)))
    return out, review


def shots_on_target(raw, look):
    m = pd.read_csv(raw / "xgabora/club-football-match-data-2000-2025/data/Matches.csv", low_memory=False,
                    usecols=["Division", "MatchDate", "HomeTeam", "AwayTeam", "HomeTarget", "AwayTarget"])
    m = m[m.Division.isin(DIV)].dropna(); c = m.Division.map(DIV)
    return pd.DataFrame(dict(date=pd.to_datetime(m.MatchDate), home=[look.get(k) for k in zip(c, m.HomeTeam)], away=[look.get(k) for k in zip(c, m.AwayTeam)],
                             home_sot=m.HomeTarget, away_sot=m.AwayTarget)).dropna().drop_duplicates(["date", "home", "away"], keep="last")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default=str(ROOT / "raw")); a = ap.parse_args()
    raw = Path(a.raw)
    base = load_base(raw)
    parts, review, look = [base], [], {}
    for label, src in (("xgabora", load_xg(raw)), ("openfootball", load_of(raw))):
        m, rv = link_names(src, base, label)
        review += rv
        if label == "xgabora": look = m
        src["home"] = [m[k] for k in zip(src.hc, src.home)]
        src["away"] = [m[k] for k in zip(src.ac, src.away)]
        parts.append(src)
    cur, rv, league, europe = load_season(ROOT / "pipeline/downloads", pd.concat(parts, ignore_index=True)); review += rv
    pd.DataFrame(review, columns="source country name n ident share votes sim ok".split()).to_csv(ROOT / "cache/name_review.csv", index=False)
    names = [("league", c, n, i) for (c, n), i in league.items()] + [("europe", *(v or ("", None))[:1], n, v and v[1]) for n, v in europe.items()]
    pd.DataFrame(names, columns=["where", "country", "name", "club"]).sort_values(["where", "country", "name"]).to_csv(ROOT / "cache/club_names.csv", index=False)

    n = len(cur); d = drop_repeats(pd.concat([cur.assign(new=1), *parts], ignore_index=True))
    # leave out every fixture this season's own sheets already hold
    key = cur.groupby(["home", "away"]).date.apply(list).to_dict()
    held = [any(abs((x - t).days) <= 2 for x in key.get((h, w), ())) for t, h, w in zip(d.date, d.home, d.away)]
    d = d[(d.new != 1) & ~np.array(held)].drop(columns="new")
    d = d.merge(shots_on_target(raw, look), on=["date", "home", "away"], how="left").sort_values(["date", "home"], kind="stable")
    d.to_parquet(ROOT / "cache/match_history.parquet", index=False)
    print(f"{len(d):,} matches of history, {n:,} from this season's sheets, {len(set(d.home) | set(d.away)):,} clubs")


if __name__ == "__main__":
    main()
