"""Put the latest downloads into data/UCL_Data.xlsx, the workbook the model reads.

Usage: python pipeline/to_excel.py [--history]

Anything typed into the workbook by hand stays. Each cell is compared three ways: the download merged last time,
the workbook, and the new download. If the workbook differs from last time, a person changed it, so it is kept and
listed. Otherwise the new download goes in. Rows added by hand stay, and rows deleted by hand stay deleted.
--history also replaces match_history and club_names with the files made by model/build_history.py.
"""
import argparse, shutil, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DOWN, BOOK = ROOT / "pipeline/downloads", ROOT / "data/UCL_Data.xlsx"
MERGED = DOWN / "merged"
GAME, SEASON = ["matchday", "home", "away"], ["competition", "home", "away"]

# sheet: (columns that identify a row, what it holds, where it comes from)
SHEETS = {
    "teams": (["team"], "The 36 clubs: country, league, pot, UEFA coefficient", "Wikipedia, 2026-27 league phase"),
    "ucl_results": (GAME, "Champions League games played: goals, cards, shots, possession", "UEFA fixture list; ESPN"),
    "ucl_fixtures": (GAME, "Champions League games still to play", "UEFA fixture list; ESPN"),
    "ucl_standings": (["team"], "League phase table today. Used only to check the simulator", "Computed from ucl_results"),
    "ucl_match_odds_draftkings": (GAME, "DraftKings prices: win, draw, loss, over and under. The market forecast uses these", "ESPN"),
    "ucl_match_odds_firms": (GAME + ["outcome", "source"], "Best price per outcome and the firm offering it", "oddspedia; sportytrader"),
    "market_top8": (["team", "firm"], "Prediction market prices for finishing in the top 8", "Polymarket; Kalshi"),
    "market_winner": (["team", "firm"], "Prices to win the competition", "bet365 via Squawka"),
    "published_forecasts": (["team", "forecaster"], "Forecasts published by others", "Opta; StatsUltra"),
    "squads_availability": (["team", "player"], "Every player: minutes, value, strongest eleven, chance of missing each matchday", "FotMob; UEFA; SoccerNews"),
    "injury_reports": (["team", "player"], "Injury news typed in by hand, with a link", "link on each row"),
    "ucl_suspensions": (["team", "player"], "Bans typed in by hand, with a link", "link on each row"),
    "uefa_list_changes": (["team", "player"], "Players taken off a club's Champions League list", "uefa.com"),
    "coaches": (["team", "coach"], "Coaches and their league record", "FotMob"),
    "ucl_player_minutes": (["matchday", "team", "player"], "Minutes and role of every player in every Champions League game", "FotMob"),
    "ucl_lineups": (["matchday", "team", "player"], "Line-ups, formations and substitutions", "ESPN"),
    "ucl_xg_teams": (["team"], "Champions League expected goals, team totals", "statz.ai"),
    "team_profiles": (["matchday", "team", "key"], "Team Profile: every number for every club as it stood before each matchday, adjusted for opponent, league, venue and red cards. percentile: 100 = most of it among the 36", "Computed by model/profiles.py"),
    "team_summary": (["team"], "Team Profile in one row: formation, coach, star player, how they play", "Computed by model/profiles.py"),
    "team_heatmap": (["kind", "team", "zone_x", "zone_y"], "Share of a club's touches, and of its defensive actions, in 120 zones. zone_x 1 = own goal, zone_y 1 = its right side. Not adjusted for opponents", "Computed by model/profiles.py"),
    "team_positions": (["team", "player"], "Average place of each regular on the pitch when he starts. avg_x 0 = own goal, avg_y 0 = right side", "Computed by model/profiles.py"),
    "matchup_games": (["matchday", "home", "away", "key"], "Profile against profile for all 144 league phase games: what each side should do, using only what was known before the matchday", "Computed by model/profiles.py"),
    "chances_by_game": (["match_id", "team"], "Goals and chances for every club in 17 competitions since 2020: expected goals, shots, big chances, touches in the box. The forecast learns each club's attack and defence from this and from match_history", "Computed from Opta match events (pannadata on GitHub)"),
    "domestic_results": (SEASON, "Every league game this season in the clubs' 16 leagues", "ESPN; football-data.co.uk; Wikipedia"),
    "domestic_tables": (["league", "team"], "League tables", "Computed from domestic_results; Wikipedia"),
    "domestic_match_odds": (SEASON + ["date", "firm"], "Opening and closing odds for league games", "football-data.co.uk"),
    "cup_results": (SEASON + ["date"], "National cup games this season", "ESPN"),
    "european_results": (SEASON + ["date"], "All UEFA competitions this season, qualifying included", "ESPN"),
    "elo_snapshot": (["team"], "Published Elo ratings, for comparison", "iddaakolik.com"),
    "style_team_match": (["match_id", "team"], "How each team played in every game this season of the 36 clubs: passing, pressing, chances, transitions. Columns explained in pipeline/style/STYLE_DATA.md", "Computed from Opta match events (pannadata on GitHub); FotMob"),
}
MANUAL = ("injury_reports", "ucl_suspensions", "uefa_list_changes")
TYPED = {"squads_availability": ["out_md7", "out_md8", "in_strongest_xi"], **{m: None for m in MANUAL}}      # yellow headers
SETTINGS = [("simulations", 100000, "How many times each forecast plays out the rest of the league phase"),
            ("market_share", 0.5, "Weight of the bookmakers in the published forecast: 0 = only our model, 1 = only the market"),
            ("half_life_days", 540, "A game this many days old counts half as much as one played today"),
            ("sd_team", 0.35, "How far clubs in one league can differ in strength (log goals)"),
            ("sd_league", 0.8, "How far leagues can differ in strength (log goals)"),
            ("euro_weight", 3, "A European game counts as this many league games")]
HISTORY = {"match_history": "Every European league and UEFA game since July 2008 that is not in the sheets above. Goals after 90 minutes. The goal ratings learn from it",
           "club_names": "Club names in this season's sheets and the matching name in match_history. Blank club = no history, its games are left out"}


def plain(x):
    """One spelling per value, so that 1, 1.0 and '1' or a date and its text compare equal."""
    if pd.isna(x): return ""
    if isinstance(x, pd.Timestamp): return str(x)[:10]
    try: return f"{float(x):.6g}"
    except (TypeError, ValueError): return str(x).strip()


def same(a, b):
    """Equal, allowing for the last decimals that Excel rounds."""
    try: return abs(float(a) - float(b)) <= 1e-5 * max(1.0, abs(float(a)))
    except (TypeError, ValueError): return a == b


def keyed(d, key):
    """Rows by key. A key that repeats gets a counter."""
    k = pd.MultiIndex.from_tuples([tuple(map(plain, r)) for r in d[key].itertuples(index=False)]) if len(d) else []
    out, seen = {}, {}
    for t, r in zip(k, d.to_dict("records")):
        n = seen[t] = seen.get(t, 0) + 1; out[(*t, n)] = r
    return out


def merge(name, key, last, book, new):
    """Three-way merge of one sheet. Returns the rows and a list of values kept because a person typed them."""
    cols = [*new.columns, *[c for c in book.columns if c not in new.columns]]
    L, B, N = keyed(last, key), keyed(book, key), keyed(new, key); out, kept = [], []
    for k, r in N.items():
        if k in L and k not in B: kept.append(f"{name}: {' | '.join(k[:-1])} stays deleted"); continue
        b, l = B.get(k), L.get(k, {})
        if b:
            for c in cols:
                mine = plain(b.get(c)); typed = not same(mine, plain(l.get(c))) if k in L else mine != ""
                if typed and not same(mine, plain(r.get(c))): r[c] = b.get(c); kept.append(f"{name}: {' | '.join(k[:-1])}: {c} = {mine or 'blank'}")
        out.append(r)
    for k, b in B.items():
        if k not in N and k not in L: out.append(b); kept.append(f"{name}: {' | '.join(k[:-1])} was added by hand")
    return pd.DataFrame(out, columns=cols), kept


def write_book(sheets, extra, settings):
    import xlsxwriter
    tmp = BOOK.with_suffix(".tmp.xlsx"); wb = xlsxwriter.Workbook(tmp, {"strings_to_urls": False, "strings_to_formulas": False, "nan_inf_to_errors": False})
    wb.formats[0].set_font_name("Arial"); wb.formats[0].set_font_size(10); F = lambda **k: wb.add_format(dict(font_name="Arial", font_size=10, **k))
    text, head, yellow, day = F(), F(bold=True, bg_color="#1F2A44", font_color="white"), F(bold=True, bg_color="#FFE699"), F(num_format="yyyy-mm-dd")
    title, wrap, typed, link = F(bold=True), F(text_wrap=True, valign="top"), F(font_color="#0000FF", bg_color="#FFFF00"), F(font_color="#0563C1", underline=1)
    a = wb.add_worksheet("About"); a.set_column(0, 0, 28, text); a.set_column(1, 1, 100, wrap); a.set_column(2, 3, 14, text); a.set_column(4, 4, 44, text)
    lines = ["Champions League forecast 2026-27: the data", "The model reads every number from this workbook. Change a cell, save, close the file and run: python update.py --no-download",
             "Yellow headers mark what is meant to be typed in: the Settings sheet, the chance a player misses a matchday (0 = plays, 1 = out), injury news, bans and list changes.",
             "Example of a row to type in injury_reports: Real Madrid | Dean Huijsen | out | 0.4 | 0.3 | Knee ligament sprain | (blank) | link | 2026-12-25",
             "To change one player's chance of missing a game right away, edit out_md7 or out_md8 in squads_availability. The three hand-typed sheets feed into it at the next full update (python update.py).",
             "A forecast is frozen once its matchday starts. After that, a change here only affects the next one.",
             "Updates keep whatever was typed in by hand, but not cell colours. The file is rewritten, so close it first."]
    for i, x in enumerate(lines): a.write(i, 0, x, title if i == 0 else text)
    r0 = len(lines) + 1
    for j, x in enumerate(("sheet", "what it holds", "rows", "columns", "source")): a.write(r0, j, x, head)
    s = wb.add_worksheet("Settings"); s.set_column(0, 1, 18, text); s.set_column(2, 2, 100, text)
    for j, x in enumerate(("setting", "value", "what it does")): s.write(0, j, x, yellow if j == 1 else head)
    for i, (n, v, w) in enumerate(settings, 1): s.write(i, 0, n, text); s.write(i, 1, v, typed); s.write(i, 2, w, text)
    a.write_url(r0 + 1, 0, "internal:'Settings'!A1", link, "Settings"); a.write(r0 + 1, 1, "Numbers the model runs on", wrap); a.write(r0 + 1, 2, len(settings), text); a.write(r0 + 1, 3, 3, text)
    for i, (name, d) in enumerate([*sheets.items(), *extra.items()], r0 + 2):
        about = SHEETS[name][1:] if name in SHEETS else (HISTORY.get(name, "Added by hand"), "schochastics, xgabora and openfootball on GitHub" if name == "match_history" else "")
        a.write_url(i, 0, f"internal:'{name}'!A1", link, name); a.write(i, 1, about[0], wrap); a.write(i, 2, len(d), text); a.write(i, 3, d.shape[1], text); a.write(i, 4, about[1], text)
        w = wb.add_worksheet(name); w.freeze_panes(1, 0); w.autofilter(0, 0, max(len(d), 1), d.shape[1] - 1)
        for j, c in enumerate(d.columns):
            hand = name in TYPED and (TYPED[name] is None or c in TYPED[name]); v = d[c]
            w.write(0, j, c, yellow if hand else head); width = max(len(str(c)) + 3, *(len(str(x)) for x in v.head(200))) if len(v) else len(str(c)) + 3
            is_date = (c in ("date", "as_of", "expected_return", "last_played", "first_league_match")) ; w.set_column(j, j, min(width, 45), day if is_date else text)
            if is_date: v = pd.to_datetime(v, errors="coerce", format="mixed").where(lambda x: x.notna(), v)
            for i2, x in enumerate(v.tolist(), 1):
                if x is None or x != x or x == "": continue
                if isinstance(x, pd.Timestamp): w.write_datetime(i2, j, x.to_pydatetime(), day)
                elif isinstance(x, bool): w.write_boolean(i2, j, x)
                elif isinstance(x, str): w.write_string(i2, j, x)
                elif hasattr(x, "year"): w.write_datetime(i2, j, x, day)
                else: w.write_number(i2, j, x)
    wb.close(); tmp.replace(BOOK)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--history", action="store_true"); a = ap.parse_args(); BOOK.parent.mkdir(exist_ok=True); MERGED.mkdir(parents=True, exist_ok=True)
    old = pd.read_excel(BOOK, sheet_name=None, engine="calamine") if BOOK.exists() else {}
    old = {k: v.dropna(how="all") for k, v in old.items()}; sheets, kept = {}, []
    for name, (key, *_) in SHEETS.items():
        f = DOWN / f"{name}.csv"; book = old.get(name)
        if not f.exists():                               # typed in by hand: the workbook is the only copy
            if book is None: raise SystemExit(f"{name}: not in the workbook and no {f}")
            sheets[name] = book; continue
        new = pd.read_csv(f)
        if book is None: sheets[name] = new; continue
        last = MERGED / f.name
        if not last.exists(): raise SystemExit(f"{last} is missing, so hand-typed values can't be told from old downloads")
        sheets[name], k = merge(name, key, pd.read_csv(last), book, new); kept += k
    hist = {n: old.get(n) for n in HISTORY}
    if a.history or hist["match_history"] is None:
        h = pd.read_parquet(ROOT / "cache/match_history.parquet").rename(columns=dict(comp="competition", hc="home_country", ac="away_country", hg="home_goals", ag="away_goals"))
        hist = {"match_history": h.replace({"stage": {"": None}}), "club_names": pd.read_csv(ROOT / "cache/club_names.csv")}
    known = {"About", "Settings", *SHEETS, *HISTORY}; extra = {**hist, **{k: v for k, v in old.items() if k not in known}}
    s = [tuple(r) for r in old["Settings"].iloc[:, :3].itertuples(index=False)] if "Settings" in old else SETTINGS
    write_book(sheets, extra, s)
    for f in DOWN.glob("*.csv"): shutil.copyfile(f, MERGED / f.name)
    print(f"{BOOK.name}: {len(sheets) + len(extra)} tables, {sum(map(len, [*sheets.values(), *extra.values()])):,} rows, {BOOK.stat().st_size / 1e6:.1f} MB")
    if kept: print(f"Kept {len(kept)} hand-typed values:\n  " + "\n  ".join(kept[:40]))


if __name__ == "__main__":
    main()
