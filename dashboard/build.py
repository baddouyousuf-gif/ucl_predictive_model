"""
The file my Tableau dashboard reads: python dashboard/build.py
Reads outputs/tracking.csv and data/UCL_Data.xlsx, writes dashboard/Tableau_Data.xlsx: Data (predictions) and the team profile tabs.
A matchday shows up once its results are in.
"""
import argparse
from pathlib import Path
import numpy as np, pandas as pd
import profiles

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
FORECAST = "blend"   # which forecast the dashboard follows: blend (half model, half market) or model
NAMES = {"Atletico Madrid": "Atlético Madrid", "Bodo/Glimt": "Bodø/Glimt", "Fenerbahce": "Fenerbahçe", "Inter Milan": "Inter"}
WDL = ("win", "draw", "loss")


def num(x, d=4):
    return None if pd.isna(x) else round(float(x), d)


def table(name):
    return pd.read_excel(ROOT / "data/UCL_Data.xlsx", sheet_name=name)


def played(path):
    t = pd.read_csv(path)
    done = t.groupby("matchday").points.transform(lambda s: s.notna().all())   # only complete matchdays
    t = t[done].sort_values(["matchday", "date", "team"])
    size = t.groupby("matchday").size()
    if not (size == 36).all():
        raise SystemExit(f"tracking.csv should have 36 teams per matchday, found {size.to_dict()}")
    for c in [f"{FORECAST}_{k}" for k in WDL]:
        if t[c].isna().any():
            raise SystemExit(f"{c} is empty for a matchday that has been played")
    return t


def domestic():
    """League place, record and last five league games for each club."""
    teams, tab, res = table("teams"), table("domestic_tables"), table("domestic_results"); out = {}
    for d, c in ((tab, "as_of"), (res, "date")): d[c] = pd.to_datetime(d[c]).dt.strftime("%Y-%m-%d")
    for r in teams.itertuples():
        l = tab[tab.league == r.league].reset_index(drop=True); i = l.index[l.team == r.team][0]; x = l.loc[i]
        g = res[(res.competition == r.league) & ((res.home == r.team) | (res.away == r.team)) & res.date.notna()].sort_values("date").tail(5)
        last = [dict(date=y.date, opp=y.away if y.home == r.team else y.home, venue="H" if y.home == r.team else "A",
                     gf=int(y.home_goals if y.home == r.team else y.away_goals), ga=int(y.away_goals if y.home == r.team else y.home_goals))
                for y in g.itertuples()]
        out[r.team] = dict(league=r.league, pos=int(i) + 1, of=len(l), as_of=x.as_of, last=last,
                           done=r.league == "Eliteserien" and int(x.played) == 30,   # Norway plays March to December
                           **{k: int(x[k]) for k in ("played", "w", "d", "l", "gf", "ga", "pts")})
    return out


def tableau(t, dom, base):
    """One flat sheet, one row per club and matchday, with names that read well in Tableau."""
    f = [t[f"{FORECAST}_{k}"] for k in WDL]; res = np.where(t.gf > t.ga, 0, np.where(t.gf == t.ga, 1, 2)); i = np.arange(len(t))
    chance = lambda v: t[[f"{v}_{k}" for k in WDL]].to_numpy()[i, res]
    d = pd.DataFrame({
        "Matchday": t.matchday, "Date": pd.to_datetime(t.date), "Status": t.kind.str.capitalize(), "Team": t.team.replace(NAMES), "Opponent": t.opponent.replace(NAMES),
        "Venue": t.venue.map({"H": "Home", "A": "Away"}), "Favourite": np.where((f[0] > f[2]) | ((f[0] == f[2]) & (t.venue == "H")), "Yes", "No"),
        "Win chance": f[0], "Draw chance": f[1], "Loss chance": f[2], "Predicted goals for": t.model_gf, "Predicted goals against": t.model_ga,
        "Goals for": t.gf.astype(int), "Goals against": t.ga.astype(int), "Score": t.gf.astype(int).astype(str) + " - " + t.ga.astype(int).astype(str), "Result": np.array(["Win", "Draw", "Loss"])[res],
        "Predicted points": 3 * f[0] + f[1], "Actual points": t.points.astype(int)})
    for k in ("Predicted", "Actual"): d[f"{k} points total"] = d.groupby("Team")[f"{k} points"].cumsum()
    d["Predicted place"], d["Actual place"] = t.pred_pos, t.actual_pos.astype(int)
    d["My chance"], d["Model alone chance"], d["Market chance"], d["Same odds chance"] = chance(FORECAST), chance("model"), chance("market"), t.matchday.astype(str).map(base)
    d["Top 8 chance before"], d["Top 24 chance before"] = t.blend_top8, t.blend_top24
    # My pick for each game in whole numbers, and the league table if every pick so far had come true
    d["Pick goals for"], d["Pick goals against"] = t.pick_gf.astype(int), t.pick_ga.astype(int); d["Pick score"] = d["Pick goals for"].astype(str) + " - " + d["Pick goals against"].astype(str)
    pick = np.where(t.pick_gf > t.pick_ga, 0, np.where(t.pick_gf == t.pick_ga, 1, 2)); d["Pick points"] = np.array([3, 1, 0])[pick]; d["Pick right"] = np.where(pick == res, "✅", "❌")
    for name, k in (("Pick form", pick), ("Form", res)):   # last five, oldest first; the matchday in front lets Tableau take the latest one
        s = pd.Series(np.array(["🟢", "⚪", "🔴"])[k], index=d.index); d[name] = d["Matchday"].astype(str) + ":" + s.groupby(d["Team"]).transform(lambda x: ["".join(x.iloc[max(0, j - 4):j + 1]) for j in range(len(x))])
    c = pd.DataFrame({"p": d["Pick points"], "gd": d["Pick goals for"] - d["Pick goals against"], "gf": d["Pick goals for"]}).groupby(d["Team"]).cumsum()
    d["Pick place"] = (c.p * 1e6 + c.gd * 1e3 + c.gf).groupby(d["Matchday"]).rank(ascending=False, method="first").astype(int)
    g = t.team.map(dom); wdl = lambda x: "".join("W" if y["gf"] > y["ga"] else "D" if y["gf"] == y["ga"] else "L" for y in x["last"])
    d["League"], d["League place"], d["League clubs"] = g.map(lambda x: x["league"]), g.map(lambda x: x["pos"]), g.map(lambda x: x["of"])
    d["League played"], d["League points"] = g.map(lambda x: x["played"]), g.map(lambda x: x["pts"]); d["League points a game"] = d["League points"] / d["League played"]
    d["League last 5"] = g.map(wdl).replace("", "no dates")
    n = d.select_dtypes("number").columns; d[n] = d[n].round(4); d = d.sort_values(["Matchday", "Team"])
    return d


def save(tabs, path):
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format="yyyy-mm-dd") as w:
        for tab, d in tabs.items():
            d.to_excel(w, sheet_name=tab, index=False); s = w.sheets[tab]; s.freeze_panes = "A2"; s.auto_filter.ref = s.dimensions
            for c, name in zip(s.columns, d.columns):
                s.column_dimensions[c[0].column_letter].width = min(60, max(11, len(name) + 2, *(len(str(v)) + 2 for v in d[name].head(300) if isinstance(v, str))))
                fmt = "0.0%" if "chance" in name and d[name].dtype == float or "share" in name.lower() else "0.00" if d[name].dtype == float and d[name].mod(1).any() else None
                for x in c[1:] if fmt else (): x.number_format = fmt
    print(f"wrote {path}: " + ", ".join(f"{k} {len(v)}" for k, v in tabs.items()))


def main():
    a = argparse.ArgumentParser(); a.add_argument("--tracking", default=ROOT / "outputs/tracking.csv")
    a.add_argument("--tableau", default=HERE / "Tableau_Data.xlsx"); a = a.parse_args()
    s = pd.read_csv(ROOT / "outputs/oos_this_season_scores.csv", dtype={"matchday": str})
    base = s[(s.forecast == "average") & (s.matchday != "all")]
    base = {r.matchday: num(np.exp(-r.logloss)) for r in base.itertuples()}; t, dom = played(a.tracking), domestic()
    save({"Data": tableau(t, dom, base), **profiles.tabs(profiles.load(), NAMES)}, a.tableau)


if __name__ == "__main__":
    main()
