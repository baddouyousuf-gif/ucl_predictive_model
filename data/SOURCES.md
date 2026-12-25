# Sources, collected 2026-12-25

Each name is a sheet in `UCL_Data.xlsx`. The raw downloads are in `pipeline/downloads/`; the model never reads them.

| Sheet | Source | Data up to |
|---|---|---|
| teams | Wikipedia, 2026-27 league phase page (pots, UEFA coefficients) | 2026-08 draw |
| ucl_results, ucl_fixtures | UEFA fixture list; ESPN (scores, cards, shots) | 2026-12-09 |
| ucl_standings | Computed from ucl_results with UEFA Article 18 | 2026-12-09 |
| tiebreak_rules.md | UEFA regulations 2026/27, Article 18 | |
| ucl_lineups | ESPN | 2026-12-09 |
| ucl_xg_teams | statz.ai (team totals) | 2026-12-09 |
| ucl_match_odds_draftkings | ESPN (DraftKings), matchdays 1-7 | 2026-12-25 |
| ucl_match_odds_firms | oddspedia, sportytrader (best price per outcome, with firm), matchday 7 | 2026-12-25 |
| market_top8 | Polymarket via offmarket.cx; Kalshi via probsee.com | 2026-12-25 |
| market_winner | bet365 via Squawka | 2026-12-15 |
| published_forecasts | Opta via Sports Illustrated; StatsUltra | 2026-12-10; 2026-12-25 |
| elo_snapshot | iddaakolik.com | 2026-12-25 |
| domestic_results | ESPN; football-data.co.uk (xG, red cards); Wikipedia (Czechia, Slovakia, Ukraine, Azerbaijan) | see domestic_tables |
| domestic_match_odds | football-data.co.uk (opening and closing odds by firm) | 2026-12-23 |
| domestic_tables | Computed from results; Wikipedia for the four leagues above | as_of column |
| cup_results, european_results | ESPN | 2026-12 |
| squads_availability, coaches, ucl_player_minutes and the hand-typed sheets | see `pipeline/SQUADS_SOURCES.md` | 2026-12-25 |
| style_team_match | Computed from Opta match events (pannadata on GitHub); FotMob for Shakhtar Donetsk and Sabah. Terms, coverage and columns: `pipeline/style/STYLE_DATA.md` | 2026-12-22 |
| chances_by_game | Computed from Opta match events (pannadata on GitHub): team totals only, 17 competitions since 2020-21 | 2026-12-22 |
| team_profiles, team_summary, team_heatmap, team_positions, matchup_games | Computed by model/profiles.py from style_team_match's source, ucl_results, coaches and squads_availability | 2026-12-25 |
| match_history | schochastics/football-data, xgabora/club-football-match-data-2000-2025 and openfootball on GitHub | 2026-09 |

Known gaps

- elo_snapshot: no LASK, Shakhtar Donetsk, Feyenoord, Slovan Bratislava or Sabah. ClubElo did not respond.
- domestic_results: xG for ten leagues. None for Norway, Austria, Czechia, Slovakia, Ukraine, Azerbaijan. Dates for the last four come from FotMob (pipeline/add_dates.py).
- ucl_xg_teams: team totals only, no xG per match.
- cup_results: main ESPN cups only; some national cups are missing. Scores include extra time (decided_in column).
- market_top8: Kalshi prices of 5 or below are thinly traded. No top 24 market found.
- ucl_match_odds files: no matchday 8 prices yet. DraftKings prices for matchdays 1-6 are the last ones ESPN shows, with no time attached. From matchday 7, collected_at (UTC) says when each price was taken.
- Yellow and red cards shown to team officials may be missing.
