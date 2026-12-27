# Reading the code

You don't need to know Python to follow this. Every script starts with a few lines in plain English saying what it does. Read those first and skip the rest until you're curious.

## The short version

```
collect data  ->  Excel workbook  ->  forecast  ->  score past rounds  ->  charts, Tableau file, README
```

`update.py` runs all of that, in that order. The Excel file `data/UCL_Data.xlsx` sits in the middle: the scripts before it fill it in, the scripts after it only read from it.

## Where to start reading

Open these five in this order. They are the whole forecast.

1. `update.py`: the list of steps.
2. `model/ratings.py`: the Bayesian attack and defence rating of every club.
3. `model/chances.py`: adds Team Profile against Team Profile, and turns both into expected goals for each side.
4. `model/simulate.py`: plays the rest of the league phase 100,000 times, with UEFA's tiebreakers.
5. `model/rounds.py`: puts it together for one matchday, mixes in the odds, saves the forecast, and scores it later.

## What runs, in order

| Step | Script | What it does |
|:-:|---|---|
| 1 | `pipeline/collect_ucl.py` | Champions League results, line-ups and DraftKings odds |
| 2 | `pipeline/collect_season.py` | League, cup and European games this season |
| 3 | `pipeline/add_dates.py` | Fills in dates missing for four small leagues |
| 4 | `pipeline/fetch_squads.py`, `pipeline/build_squads.py` | Squads, injuries, bans, strongest elevens |
| 5 | `pipeline/to_excel.py` | Puts it all in the workbook and keeps anything you typed in by hand |
| 6 | `model/profiles.py` | Rebuilds the Team Profile sheets, then step 5 runs again. Skipped on Windows or without the full style data |
| 7 | `model/test_simulate.py` | Checks that the simulator still reproduces real tables |
| 8 | `model/rounds.py` | The forecast, and the scores of past rounds |
| 9 | `model/charts.py`, `model/predictions_book.py`, `dashboard/build.py`, `model/readme.py` | Charts, predictions workbook, the file Tableau reads, README |

Helpers used by the steps above: `engine.py` (goal rates for any list of games), `inputs.py` (injuries and odds), `workbook.py` (reads the Excel file), `style_history.py` and `style_names.py` (what the profiles expect in a game, and matching club names), `metrics.py` (scoring rules), and `profile_metrics.py`, `profile_ratings.py`, `profile_squad.py` (the parts of a Team Profile).

## Not part of a normal round

- **The tests behind the README:** `test_style.py` (does playing style help?), `test_market.py` (against the bookmakers), `test_past_tables.py` (final tables of the last two seasons), `test_profiles.py`.
- `absences.py`: learns from past games what a missing regular costs, and tests it. The result is `outputs/absence_effect.json`, which `rounds.py` applies to the injury list.
- **The old model:** `trees.py`, `walkforward.py`, `blend.py`. The first version used boosted trees. They stay only so the comparison can be repeated. `features.py` belongs to it too, but still supplies the Elo comparison.
- `build_history.py` and `rebuild.sh`: rebuild the match history and all the tests from scratch.
- `pipeline/snapshots_2026_12_25.py`: numbers copied by hand from web pages on that day.

`outputs/draft_2026-12-25/` is the first version's forecast, kept to compare with. The current forecasts are in `outputs/predictions/`. When a round gets a new forecast before it starts, the one from the earlier day moves to `outputs/earlier_forecasts/`.

## What the README shows

One round ahead and one round back. After a round, `model/readme.py` puts the next forecast on top, turns the last forecast into a review, and moves the older review to `past_matchdays.md`. The only part to write by hand is "What I found".

## Running it on Windows

1. Install Python 3.12 or newer from python.org. Tick **Add python.exe to PATH**.
2. In VS Code: **File > Open Folder**, pick this folder, then **Terminal > New Terminal**.
3. Once only: `py -m pip install -r requirements.txt`
4. Close the Excel file, then run one of these:

```
py update.py --no-download      forecast from what is in the workbook
py update.py                    collect new data first
```

The first usually takes a few minutes, the second takes longer. Both print each step as they go. To see it react, open `data/UCL_Data.xlsx`, go to the `Settings` sheet, change `market_share` from 0.5 to 0, save, close, and run the first line. The forecast now ignores the bookmakers. Put it back after.

Everything the forecast needs is in this folder. The only thing left out is the full pass-by-pass data (3.6 GB, and not mine to share). Without it, the forecast runs as normal, but the Team Profile sheets and the `chances_by_game` sheet don't pick up new games. The script tells you when that happens.

A forecast is frozen once its matchday starts, so running this can't change the past ones.
