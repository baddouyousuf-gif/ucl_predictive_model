"""Team profiles for the dashboard: extra tabs in Tableau_Data.xlsx. Called by build.py."""
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
SHEETS = ["team_summary", "team_profiles", "team_heatmap", "team_positions"]


def load():
    d = pd.read_excel(ROOT / "data/UCL_Data.xlsx", sheet_name=SHEETS)
    return {**d, "pairs": pd.read_csv(ROOT / "outputs/profiles/matchup_pairs.csv")}


# The style numbers shown on the Team Profile page, with short names
SHORT = {"Possession": "Possession", "Pass accuracy": "Pass accuracy", "Passes that are long balls": "Long balls", "Passes per spell of possession": "Passes per spell on the ball",
         "Goals": "Goals", "Expected goals, no penalties": "Expected goals", "Big chances": "Big chances", "Shots": "Shots", "Passes before an open-play goal": "Passes before a goal",
         "Goals allowed": "Goals allowed", "Shots allowed": "Shots allowed", "Big chances allowed": "Big chances allowed", "Balls won high up the pitch": "Balls won high up",
         "Top scorer's share of goals": "Top scorer's share of goals", "Main man's share of chances (shots and the passes before them)": "Main man's share of chances"}


def tabs(d, names):
    """Tab name -> table, with column names that read well in Tableau. Each tab is one row per thing, so nothing is summed by accident."""
    nice = lambda s: s.replace(names); s, p, h, x, m = d["team_summary"], d["team_profiles"], d["team_heatmap"], d["team_positions"], d["pairs"]
    few = set(p[(p.few_games == 1) & (p.matchday == p.matchday.max())].team)
    return {
        "Teams": pd.DataFrame({"Team": nice(s.team), "How they play": s.how_they_play, "Main formation": s.main_formation, "Coach": s.coach, "Coach since": s.coach_since,
                               "Top scorer": s.top_scorer, "Top scorer share of goals": s.top_scorer_share_of_goals / 100, "Main man": s.main_man, "Main man share of chances": s.main_man_share_of_chances / 100,
                               "Games used": s.games, "Few games": np.where(s.team.isin(few), "Yes", "No"), "Data up to": s.as_of}),
        "Profile": pd.DataFrame({"Profile team": nice(p.team), "Before matchday": p.matchday, "Latest": np.where(p.matchday == p.matchday.max(), "Yes", "No"), "Group": p.group, "Metric": p.metric, "Value": p.value, "Unit": p.unit,
                                 "Rank among 36 (0 to 100)": p.percentile, "Better when": p.higher_is_better.map({"yes": "higher", "no": "lower", "neither": "neither"}), "Player": p.star.fillna(""), "Short name": p.metric.map(SHORT).fillna(""),
                                 "Shown as": [f"{v:.0f}%" if u == "%" else f"{v:.1f}" for v, u in zip(p.value, p.unit)], "Predicts next game": p.predicts_next_game}),
        "Heat map": pd.DataFrame({"Heat map team": nice(h.team), "Kind": h.kind.str.capitalize(), "Zone along pitch": h.zone_x, "Zone across pitch": h.zone_y, "Share": h.share, "Compared with average club": h.compared_with_average}),
        "Positions": pd.DataFrame({"Positions team": nice(x.team), "Player name": x.player, "Position": x.position, "Up the pitch": x.avg_x, "Across the pitch": x.avg_y, "Minutes": x.minutes, "Starts": x.starts,
                                   "Touches per 90": x.touches_per_90, "Main eleven": np.where(x.main_eleven == 1, "Yes", "No")}),
        "Matchups": pd.DataFrame({"Home team": nice(m.home), "Away team": nice(m.away), "Expected number": m.metric, "Expected unit": m.unit, "Home expected": m.home_expected, "Away expected": m.away_expected}),
    }
