"""Refresh the playing style data. Run it after a round, then run update.py so the workbook picks it up.

Usage: python pipeline/style/update_style.py STYLE_DIR

STYLE_DIR is outside the repo ("UCL Style Data"). It gets the full tables, every season since 2020-21.
The repo only gets pipeline/downloads/style_team_match.csv: team totals for this season's games of the 36 clubs.
"""
import subprocess, sys, tempfile
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent; REPO_OUT = HERE.parent / "downloads"
THIS_SEASON = "('2026-2027', '2026')"        # Norway plays by calendar year

# empty columns would otherwise be read as text
NUMBERS = ", ".join(f"'{c}': 'DOUBLE'" for c in ("possession", "shots", "shots_on_target", "corners", "xg", "passes_completed", "fouls", "offsides"))


def main():
    style = Path(sys.argv[1]).resolve(); assert HERE.parent.parent not in [style, *style.parents], "Keep STYLE_DIR outside the repo"
    raw = style / "raw"; REPO_OUT.mkdir(parents=True, exist_ok=True); run = lambda *c: subprocess.run([sys.executable, *map(str, c)], check=True)
    run(HERE / "download_style.py", raw)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); run(HERE / "build_style.py", raw, t, "--events")
        run(HERE / "fetch_small_leagues.py", style / "fotmob", t / "small.csv")
        for name in ("team_match", "player_match", "shots", "sequences", "zones", "events"):
            order = {"events": "match_id, order_in_match", "sequences": "date, match_id, seq"}.get(name, "date, match_id, team")
            target = style / ("events_this_season.parquet" if name == "events" else f"{name}.parquet")
            rows = f"select * from read_parquet('{t}/{name}/*.parquet')"
            if name == "team_match": rows = f"select *, null::double as shots_on_target, null::double as corners, null::double as offsides from ({rows}) union all by name select * replace (match_id::varchar as match_id, season::varchar as season, date::varchar as date) from read_csv('{t}/small.csv', types = {{{NUMBERS}}})"
            duckdb.sql(f"copy ({rows} order by {order}) to '{target}' (format parquet, compression zstd)")
    duckdb.sql(f"""copy (select * exclude (shots_on_target, corners, offsides) from '{style}/team_match.parquet' where season in {THIS_SEASON}
        and match_id in (select match_id from '{style}/team_match.parquet' where team_in_ucl36) order by date, match_id, venue desc) to '{REPO_OUT}/style_team_match.csv' (header)""")

    chances(style)


def chances(style):
    """The few columns the forecast needs, for every game: sheet chances_by_game."""
    duckdb.sql(f"""copy (select match_id, season, date, competition, team, opponent, venue, goals, goals_against, round(npxg, 3) as npxg, shots, shots_not_penalty, touches_opp_box, big_chances
        from '{style}/team_match.parquet' order by date, match_id, venue desc) to '{REPO_OUT}/chances_by_game.csv' (header)""")


if __name__ == "__main__": main()
