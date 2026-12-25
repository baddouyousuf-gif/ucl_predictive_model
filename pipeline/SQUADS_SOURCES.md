# Squad data: sources and refresh

Collected 25 December 2026.

| Data | Source |
|---|---|
| Squads, market values, league minutes, goals, assists, ratings, injuries, line-ups, coaches | fotmob.com |
| Champions League squad lists, minutes, goals, assists, yellow cards | gaming.uefa.com (UEFA Fantasy) |
| Injury types and return dates, second source | soccernews.com |
| Changes to the Champions League squad lists | uefa.com, entered by hand in the `uefa_list_changes` sheet |
| Champions League bans | link on each row of the `ucl_suspensions` sheet |
| Injury news missing or disputed on the sites above | link on each row of the `injury_reports` sheet |

Refresh: `python update.py` does it. Update the `injury_reports`, `ucl_suspensions` and `uefa_list_changes` sheets of `data/UCL_Data.xlsx` first.

Fields:

- `out_md7`, `out_md8`: estimated from the expected return date, 50% when the match falls 3 days after it and 12% when it falls 15 days after. 1 for players banned or outside the Champions League squad list. 0 means no known problem.
- `in_strongest_xi`: starts when in the matchday squad (75%) and market value rank within the club (25%), fitted to the club's usual formation. Injured players can be included. Players outside the Champions League list are not.
- `minutes_share`: league and Champions League minutes. Champions League only for Sabah, Shakhtar Donetsk and Slovan Bratislava.
- `ucl_player_minutes` lists unavailable players for only some matches.
