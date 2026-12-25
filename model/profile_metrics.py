"""Every measured number in a team profile, in one list, and the game table it is measured from.

A metric is top / bottom * scale, for example shots per 100 passes. Both parts are added up inside each game and a game counts
in proportion to its bottom part. A metric whose columns are missing from the data is skipped, never filled in.
"""
import os
from collections import namedtuple
from pathlib import Path
import numpy as np, pandas as pd
import workbook as W

# Pass-by-pass data. It is not ours to publish, so it sits outside this folder.
STYLE = Path(os.environ.get("STYLE_DATA", W.ROOT.parent / "UCL Style Data"))
HALF_LIFE = 240                                                              # days; chosen in test_profiles.py
THIS_SEASON = ("2026-2027", "2026")
M = namedtuple("M", "key group name against unit top bottom scale zero_sum good good_against", defaults=(None, 1, False, "neither", "neither"))
BALL, WHERE, CHANCE, PRESS, DEF = "With the ball", "Where they play", "Creating chances", "Pressing", "Defending"
N = None
# against: name of the same number when it is what opponents manage. None = not shown (or it only repeats the first).
# good: is a high number better? Style is neither.
METRICS = [
    M("possession", BALL, "Possession", N, "%", "possession", N, 1, True),
    M("passes_per_spell", BALL, "Passes per spell of possession", N, "passes", "sequence_passes_total", "sequences"),
    M("long_spells", BALL, "Spells of 10 or more passes", N, "per game", "sequences_10_passes"),
    M("speed", BALL, "Speed up the pitch", N, "metres per second", "upfield_metres_total", "upfield_seconds_total"),
    M("long_balls", BALL, "Passes that are long balls", N, "%", "long_balls", "passes", 100),
    M("long_goal_kicks", BALL, "Goal kicks hit long", N, "%", "goal_kicks_long", "goal_kicks", 100),
    M("pass_accuracy", BALL, "Pass accuracy", N, "%", "passes_completed", "passes", 100, False, "yes"),
    M("take_ons", BALL, "Dribbles tried", N, "per game", "take_ons"),
    M("press_resistance", BALL, "Passes completed per ball lost in own 40%", N, "passes", "passes_completed", "opp_high_turnovers", 1, False, "yes"),
    M("territory", WHERE, "Share of final-third touches in the game", N, "%", "field_tilt", N, 100, True, "yes"),
    M("touch_height", WHERE, "Average touch position up the pitch", N, "0 to 100", "avg_touch_x"),
    M("left", WHERE, "Attacks down the left", N, "% of final-third touches", "final_third_left_touches", "touches_final_third", 100),
    M("centre", WHERE, "Attacks through the middle", N, "% of final-third touches", "final_third_centre_touches", "touches_final_third", 100),
    M("right", WHERE, "Attacks down the right", N, "% of final-third touches", "final_third_right_touches", "touches_final_third", 100),
    M("crosses", WHERE, "Crosses per 100 final-third touches", N, "crosses", "crosses", "touches_final_third", 100),
    M("goals", CHANCE, "Goals", "Goals allowed", "per game", "goals", N, 1, False, "yes", "no"),
    M("npxg", CHANCE, "Expected goals, no penalties", "Expected goals allowed, no penalties", "per game", "npxg", N, 1, False, "yes", "no"),
    M("shots", CHANCE, "Shots", "Shots allowed", "per game", "shots", N, 1, False, "yes", "no"),
    M("shot_quality", CHANCE, "Expected goals per shot", "Expected goals per shot allowed", "goals", "npxg", "shots_not_penalty", 1, False, "yes", "no"),
    M("box_touches", CHANCE, "Touches in the opponent's box", "Touches allowed in own box", "per game", "touches_opp_box", N, 1, False, "yes", "no"),
    M("big_chances", CHANCE, "Big chances", "Big chances allowed", "per game", "big_chances", N, 1, False, "yes", "no"),
    M("set_piece_xg", CHANCE, "Expected goals from set pieces", "Expected goals allowed from set pieces", "per game", "set_piece_xg", N, 1, False, "yes", "no"),
    M("counter_xg", CHANCE, "Expected goals from counter-attacks", "Expected goals allowed from counter-attacks", "per game", "counter_xg", N, 1, False, "yes", "no"),
    M("fast_attacks", CHANCE, "Fast attacks", "Fast attacks allowed", "per game", "fast_attacks", N, 1, False, "yes", "no"),
    M("passes_before_shot", CHANCE, "Passes before a shot", N, "passes", "passes_before_shot_total", "shots_not_penalty"),
    M("passes_before_goal", CHANCE, "Passes before an open-play goal", N, "passes", "passes_before_open_play_goal_total", "goals_from_open_play"),
    M("pressing", PRESS, "Pressing actions per 100 opponent passes", "Pressing actions faced per 100 own passes", "actions", "def_actions_high", "opp_passes_own_60", 100),
    M("high_wins", PRESS, "Balls won high up the pitch", "Balls lost high up to the opponent", "per game", "high_turnovers", N, 1, False, "yes", "no"),
    M("high_win_shots", PRESS, "Shots after winning the ball high", "Shots allowed after losing it high", "per game", "high_turnover_shots", N, 1, False, "yes", "no"),
    M("ball_win_height", DEF, "Where they win the ball (substitute for line height)", N, "0 to 100", "ball_win_x"),
    M("def_height", DEF, "Where they make tackles and challenges (substitute for line height)", N, "0 to 100", "avg_def_action_x"),
    M("offsides_won", DEF, "Opponents caught offside (substitute for line height)", "Times caught offside", "per game", "offsides_won"),
    M("fouls", DEF, "Fouls", "Fouls won", "per game", "fouls"),
    M("aerials", DEF, "Headers won", N, "%", "aerials_won_pct", N, 1, True, "yes"),
    M("duels", DEF, "Duels won", N, "%", "duels_won_pct", N, 1, True, "yes"),
]
DATE = "date comp europe team opp league opp_league venue red".split()


def red_cards(g):
    """Own minus opponent's red cards, from the workbook. Only this season's games of the 36 clubs have them; 0 elsewhere."""
    clubs = set(W.table("teams").team); known = {}
    for name in ("ucl_results", "domestic_results"):
        d = W.table(name); d = d[d.date.notna() & d.home_red.notna() & d.away_red.notna()]
        for r in d.itertuples():
            for t, v in ((r.home, r.home_red - r.away_red), (r.away, r.away_red - r.home_red)):
                if t in clubs: known[(t, pd.Timestamp(r.date))] = v
    day = pd.Timedelta(days=1); k = g.team.isin(clubs) & g.season.isin(THIS_SEASON)
    own = pd.Series({i: next((known[(t, x)] for x in (d, d - day, d + day) if (t, x) in known), np.nan) for i, t, d in zip(g.index[k], g.team[k], g.date[k])}, dtype=float).reindex(g.index)
    other = -own.groupby(g.match_id).transform("sum").where(own.isna() & own.notna().groupby(g.match_id).transform("any")); return own.fillna(other).fillna(0.0)


def games(g=None):
    """One row per club per game since 2020, every club in the leagues and European competitions covered. g: a table to use instead of the file."""
    g = pd.read_parquet(STYLE / "team_match.parquet") if g is None else g; g["date"] = pd.to_datetime(g.date); g = g.sort_values(["date", "match_id", "team"]).reset_index(drop=True)
    g = g.rename(columns=dict(competition="comp", opponent="opp")); g["europe"] = g.comp.isin(["UCL", "UEL", "Conference_League"]).astype(float)
    g["venue"] = g.venue.map({"home": .5, "away": -.5}).fillna(0.0).astype(float)
    home = g[g.europe == 0].groupby("team").comp.last(); g["league"], g["opp_league"] = (g[c].map(home).fillna("other league") for c in ("team", "opp"))
    g["season"] = g.season.astype(str)
    if "high_turnovers" in g: g = g.merge(g[["match_id", "team", "high_turnovers"]].rename(columns=dict(team="opp", high_turnovers="opp_high_turnovers")), on=["match_id", "opp"], how="left")
    for c in ("aerials", "duels"):
        if c in g: g[f"{c}_won_pct"] = (100 * g[f"{c}_won"] / g[c]).where(g[c] > 0)
    g["red"] = red_cards(g); return g


def observed(g, m, until=None, half_life=None):
    """The rows one metric is fitted on: games before a date, older ones counting less. y = the number, w = how much it counts."""
    if m.top not in g or (m.bottom and m.bottom not in g): return None
    if until is not None: g = g[g.date < until]
    age = ((until if until is not None else g.date.max()) - g.date).dt.days; fade = .5 ** (age / (half_life or HALF_LIFE)); keep = fade > .05; g, fade = g[keep], fade[keep]
    d = g[DATE + ["season"]].copy(); top = g[m.top].astype(float)
    if m.bottom is None: d["y"] = top * m.scale; d["w"] = fade; d["raw_w"] = 1.0
    else: b = g[m.bottom].astype(float).where(g[m.bottom] > 0); d["y"] = top / b * m.scale; d["raw_w"] = b; d["w"] = fade * b / b.mean()
    return d[d.y.notna()]
