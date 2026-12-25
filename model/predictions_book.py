"""Step 8. Every forecast and score in one workbook: outputs/UCL_Predictions.xlsx. Built from the frozen files, never edited by hand."""
import json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT / "outputs"; PRED = OUT / "predictions"


def stack(kind):
    parts = []
    for f in sorted(PRED.glob("matchday_??.json")):
        i = json.load(open(f)); d = pd.read_csv(str(f)[:-5] + f"_{kind}.csv")
        parts.append(d.assign(made_before_matchday=i["matchday"], kind=i["kind"], data_until=i["data_until"]))
    d = pd.concat(parts, ignore_index=True); first = ["made_before_matchday", "kind", "data_until"]
    return d[first + [c for c in d if c not in first]]


def main():
    m = stack("matches"); a, b = stack("average"), stack("final"); a.insert(3, "table_after", a.made_before_matchday); b.insert(3, "table_after", 8)
    averages = pd.concat([a, b[b.made_before_matchday < 8]], ignore_index=True); T = pd.read_csv(OUT / "tracking.csv"); h = T[T.venue == "H"].rename(columns=dict(team="home", opponent="away", gf="home_goals", ga="away_goals"))
    m = m.merge(h[["matchday", "home", "away", "home_goals", "away_goals"]], on=["matchday", "home", "away"], how="left")
    sheets = dict(tracking=T, scores=pd.read_csv(OUT / "oos_this_season_scores.csv"), match_forecasts=m, predicted_tables=stack("table"), simulated_averages=averages, place_chances=stack("places"), past_games=pd.read_csv(OUT / "past_european_games.csv", parse_dates=["date"]), style_tests=pd.read_csv(OUT / "style_tests.csv"))
    about = [("tracking", "One row per club and matchday: the forecast, the result, predicted and actual place. The dashboard reads this"),
             ("scores", "How each forecast scored per matchday. Lower log loss is better. average = same odds for every game"),
             ("match_forecasts", "Every match forecast, including later games as seen from each matchday. pick_ columns: my pick for the score. Goals are filled in once the game a forecast was made for is played. profile_ columns: what each side should create, one profile against the other"),
             ("predicted_tables", "The league table after each matchday if all my picks came true: real points before it plus 3, 1 or 0. place_low to place_high holds the club 8 times in 10"),
             ("simulated_averages", "Averages of the 100,000 simulations, so points and goals have decimals. table_after 8 = the end of the league phase"),
             ("place_chances", "Chance of every final place, for every club, before each matchday"),
             ("past_games", "Test forecasts for European games of 2022-23 to 2025-26. Each one uses only earlier games. win = home win"),
             ("style_tests", "Does playing style help? Every version scored on games it had not seen. Lower log loss is better. vs_ columns: change against another version, with its error")]
    notes = pd.DataFrame(about, columns=["sheet", "what it holds"])
    notes.loc[len(notes)] = ["versions", "model = my goal ratings and team profiles; market = betting odds; blend = the two mixed, the published forecast"]
    notes.loc[len(notes)] = ["kind", "replayed = made after the matchday using only what was known before it; live = made before it"]
    with pd.ExcelWriter(OUT / "UCL_Predictions.xlsx", engine="xlsxwriter") as x:
        F = lambda **k: x.book.add_format(dict(font_name="Arial", font_size=10, **k)); text, head, day = F(), F(bold=True, bg_color="#1F2A44", font_color="white"), F(num_format="yyyy-mm-dd")
        for n, d in {**sheets, "about": notes}.items():
            w = x.book.add_worksheet(n); w.freeze_panes(1, 0); w.autofilter(0, 0, len(d), d.shape[1] - 1)
            for j, c in enumerate(d.columns):
                w.write(0, j, str(c), head); date = c in ("date", "forecast_date", "data_until"); v = pd.to_datetime(d[c]) if date else d[c]
                w.set_column(j, j, min(max(len(str(c)) + 3, *(len(str(z)) for z in d[c].head(100))), 120), text)
                for i, z in enumerate(v.tolist(), 1):
                    if z is None or z != z: continue
                    if date: w.write_datetime(i, j, z.to_pydatetime(), day)
                    elif isinstance(z, str): w.write_string(i, j, z)
                    elif isinstance(z, bool): w.write_boolean(i, j, z)
                    else: w.write_number(i, j, z)
    print(f"UCL_Predictions.xlsx: {', '.join(f'{k} {len(v):,}' for k, v in sheets.items())}")


if __name__ == "__main__":
    main()
