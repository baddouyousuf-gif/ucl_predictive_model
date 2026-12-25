# Playing style data

Collected 25 December 2026. Refresh after a round: `python pipeline/style/update_style.py "../UCL Style Data"`, then `python update.py`. The download is about 3.6 GB the first time.

## Sources and terms

| Data | Source | Terms |
|---|---|---|
| Every pass, shot, tackle and other action, with its place on the pitch | Opta match data, from the public `opta-latest` release of github.com/peteowen1/pannadata | The release has no licence, and Opta owns the data. We use it for analysis and do not share it |
| Expected goals (xG) | A model by the maintainer of pannadata. It is not Opta's own xG | As above |
| Possession and shots in Shakhtar Donetsk's league games | fotmob.com match pages | Not for republishing in bulk |

What goes in the repo: `pipeline/downloads/style_team_match.csv` and the `style_team_match` sheet. They hold team totals per game that we computed.
What stays out: actions, single shots and player rows. They are in the `UCL Style Data` folder next to this project and are never committed.

## What is covered

- 30,229 games since 2020-21, in 17 competitions. The Champions League, Europa League, Conference League and 14 domestic leagues.
- This season: every league phase game so far, and every league game of 34 of the 36 clubs.
- Shakhtar Donetsk and Sabah: no action data exists for the Ukrainian and Azerbaijani leagues. Their style comes from the Champions League only (6 league phase games each, plus qualifiers for Sabah). Shakhtar's league games have possession and shots for 9 of 15. Sabah's have only the score.
- Norway: about half the games in 2021 to 2024. Seasons there are calendar years, so this season is `2026`.
- 82 games with a feed cut short were left out, nearly all in the 2023-24 European cups.
- National cups are not included.

## Rules

- x runs from 0 (own goal line) to 100 (opponent's goal line). y runs from 0 (the team's right) to 100 (its left). Both teams attack left to right.
- Blank means not known. It never means zero.
- To average a ratio over games, add up the two totals first, then divide.

## Columns of style_team_match that need explaining

| Column | Meaning |
|---|---|
| goals, goals_against | Official score, own goals included |
| possession | Share of the passes, in percent |
| field_tilt | Share of both teams' touches in the attacking third |
| ppda | Opponent passes in its own 60% of the pitch, for each defensive action there. Low = heavy pressing. Runs higher than other sites, so use it to compare teams |
| high_turnovers | Ball won in open play within 40 m of the opponent's goal |
| fast_attacks | Ball won in own half, then a shot or a touch in the box within 15 seconds |
| counter_shots, counter_xg | Shots Opta marks as fast breaks |
| offside_line_x | Average place of opponents caught offside. A stand-in for how high the defence plays |
| avg_def_action_x, ball_win_x | Where the team tackles, intercepts, challenges and fouls (average), and where it wins the ball (median) |
| passes_before_goal, passes_before_shot | Completed passes in the same spell of possession. A spell ends when the opponent controls the ball or play restarts. Penalties and own goals are left out |
| passes_before_open_play_goal_total | The same, without corners and set pieces |
| upfield_metres_per_second | How fast open-play moves of three or more passes go forward |
| final_third_passes | Passes played from the attacking third |
| progressive_passes | Completed passes that go at least 10% of the pitch forward, from 40% up the pitch or further |
| set_piece_xg | Corners and free kicks |
| minutes_ahead, minutes_level, minutes_behind | Time spent in each state of the score |

## Checks

- Against Opta's official totals in this season's Champions League and Premier League: passes, tackles, interceptions, recoveries and shots agree within about 1%. Touches run about 6% higher.
- In the league phase, every difference between the shots and the final score is an own goal.
- Not measurable without player tracking: how compact a team is, movement off the ball, true defensive line height.
