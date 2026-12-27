# Champions League Forecast 2026-27

<!-- auto:question -->
**Who wins on matchday 7, and what does the table look like after it?**
<!-- /auto:question -->

This grew out of my [El Clásico forecast](https://github.com/baddouyousuf-gif/elclassico-prediction-for-oct-25-2026). That model gave Barça 63%. Madrid won 2-1. The main lesson was that Barça's attack looked unstoppable because it had been scoring five against weak teams. So this time every goal is judged by who it was scored against, across 221,000 matches.

> **These are early predictions, based on previous data.** They will change after every round as results, injuries and odds come in. That's the point: I want to see whether they get better.

**How I publish.** I started this after matchday 6, so matchdays 1 to 6 were all posted at once, after they were played. For those I *replayed* the season: each forecast uses only what was known before that matchday started. From matchday 7 on, every forecast is posted *before* the games and scored after them. If I update one before the round starts, the older version stays in the repo with its date.

**Jump to:** [How I'm doing](#how-im-doing) · [Methods](#methods) · [Data](#the-data) · [This round](#this-round) · [Limits](#limits) · [Run it](#run-it)

---

## How I'm doing

<!-- auto:record -->
![Predicted against actual](outputs/charts/track_record.png)

| Matchday | | Favourites won | Favourites' points: predicted | actual | Chance I gave what happened | Bookmakers | Same odds for every game |
|:-:|---|:-:|:-:|:-:|:-:|:-:|:-:|
| 1 | replayed | 14 of 18 | 38 | 44 | 53% | 54% | 38% |
| 2 | replayed | 12 of 18 | 34 | 37 | 40% | 38% | 38% |
| 3 | replayed | 12 of 18 | 37 | 39 | 44% | 44% | 38% |
| 4 | replayed | 15 of 18 | 35 | 46 | 48% | 49% | 36% |
| 5 | replayed | 10 of 18 | 38 | 34 | 42% | 44% | 35% |
| 6 | replayed | 6 of 18 | 32 | 25 | 28% | 29% | 31% |
| **All** | | **69 of 108** | **215** | **225** | **42%** | **42%** | **36%** |

**Is it getting better or worse?** So far worse: the chance I gave to what actually happened has dropped by about 3 points per matchday. Part of that isn't the model: giving every game the same odds lost 1.4 a matchday, so the results themselves got less predictable. With 6 matchdays, one odd round can still swing the line, so I wouldn't read much into it yet.
<!-- /auto:record -->

**Interactive version:** [my Tableau dashboard](https://public.tableau.com/views/ChampionsLeague2026-27Forecast/Predictions). Pick a matchday and a team to see how they did against my prediction. The data behind it is in [`dashboard/Tableau_Data.xlsx`](dashboard/Tableau_Data.xlsx).

---

## Methods

1. **Bayesian goal ratings.** Every club in Europe gets an attack and a defence rating, estimated together, so beating a weak team 5-0 doesn't count like beating a strong one 5-0. Domestic leagues give most of the evidence, and European games connect the leagues to each other. Being Bayesian, it also knows how unsure it is.
2. **Team Profile against Team Profile.** Each club has a profile of 35 numbers: possession, pressing, passes before a goal, xG and so on, all adjusted for who they were playing. For every game, the model sets what one side usually creates against what the other usually allows. Six of the numbers feed the forecast: goals, xG, shots, shot quality, big chances and touches in the box. The other 29 describe how a team plays, but they didn't improve the predictions (see below).
3. **Missing regulars.** When a club loses players from its strongest eleven to injuries or bans, it scores a bit less and concedes a bit more. The size of the effect comes from past games (see below). Live forecasts only: I don't have old injury lists to replay with.
4. **The market.** The published forecast is halfway between my model and DraftKings' odds. My model's own odds are listed next to theirs for every game.
5. **Monte Carlo.** 100,000 simulations of the matchday, with UEFA's ten official tiebreakers.

### Does playing style help?

I tested it on 20,601 games from 2022-23 to this autumn. Every version learned from earlier seasons only, then forecast games it had never seen. Log loss, lower is better:

| | All games | Europe | Champions League |
|---|:-:|:-:|:-:|
| Goal ratings only | 0.9753 | 0.9442 | 0.9106 |
| **+ chance creation from the profiles** | **0.9680** | **0.9386** | **0.9068** |
| + the other 29 style numbers | 0.9678 | 0.9404 | 0.9114 |
| + style clashes (pressing against build-up, crosses against headers...) | 0.9681 | 0.9381 | 0.9087 |
| + boosted trees looking for their own patterns | 0.9677 | 0.9396 | 0.9062 |

**How many chances a team creates and allows helps. How it plays doesn't add anything on top.** My guess is that good pressing or good possession already shows up in the chances. So the bold row is the model.

The gain is clear over all games (0.007, 95% range 0.006 to 0.009) and likely in Europe (0.006, range 0.001 to 0.011). In the Champions League alone there are only 861 games, and that's too few to be sure (0.004, range -0.004 to 0.012).

### Do missing players matter?

Yes. For every past game I took the eleven players with the most minutes for each club and checked who didn't play at all. A regular who normally plays every minute costs his team about 3% of its goals, and the other side scores about 4% more. Same kind of test, on seasons the model hadn't seen:

| | Games | Without this | With it | Change (95% range) |
|---|:-:|:-:|:-:|:-:|
| All games | 20,777 | 0.9674 | **0.9654** | -0.0020 (-0.0027 to -0.0013) |
| Europe | 2,691 | 0.9370 | **0.9361** | -0.0008 (-0.0030 to 0.0013) |
| Champions League | 876 | 0.9048 | **0.9020** | -0.0027 (-0.0064 to 0.0009) |

It's clear over all games. In Europe alone it points the same way, but it could still be luck. One catch: the test knows who really played, and before a matchday I only have injury news. So expect a smaller gain in my forecasts.

I also tried rest days, the previous game's line-up and giving recent games more weight. The first two didn't help. The third helped in the leagues but not in Europe, so I left it out.

### New model against my first one

My first version, from 25 December, mixed the goal ratings with boosted trees and had no profiles.

| | First version | This one | Bookmakers |
|---|:-:|:-:|:-:|
| 1,479 European games, 2022 to 2026 | 0.930 | **0.923** | no odds |
| This season, matchdays 1 to 6 (108 games) | **0.892** | 0.904 | 0.859 |

It's better on the past seasons and slightly worse on this one. 108 games can't settle that, so I went with the bigger test. The trees went out: once the profiles were in, they stopped helping.

### Against the bookmakers

I don't have old Champions League odds, so I compared on 12,332 league games. The bookmakers win: 0.961 against 0.973 for my model. The half-and-half mix gets 0.964. Knowing which regulars are missing brings my model down to 0.970, about a fifth of the way to them. If I only wanted the lowest number, I'd copy the odds. **Going halfway is my choice, not something the tests picked:** I want a forecast that is still mine, with the market keeping it honest. It's one cell in the Settings sheet.

### Can it call the final table?

I also forecast how the league phase ends: every club's chance of the top 8, the top 24 and each place. Those numbers change too much to put here yet, so they're saved in [`outputs/UCL_Predictions.xlsx`](outputs/UCL_Predictions.xlsx) and get scored at the end. As a test, I stood after matchday 6 in 2024-25 and 2025-26 and forecast the final table. Brier score, lower is better:

| | My model | Knowing only the table and the fixtures | Copying the table as it stood |
|---|:-:|:-:|:-:|
| Top 8 | **0.098** | 0.100 | 0.167 |
| Top 24 | **0.082** | 0.089 | 0.139 |

It got 10 of the 16 top 8 clubs and 44 of the 48 top 24 clubs. The range that should hold a club 8 times in 10 held 52 of 72, a bit under. After six matchdays most of the table is already decided, so knowing the teams adds little. And it's only two seasons.

<details><summary>Are the match percentages honest?</summary>

![Calibration](outputs/charts/calibration.png)

Mostly yes. The weak spot is the very biggest favourites: when the model said about 94%, it happened 78% of the time. That's a small group, but it's worth watching.

</details>

---

## The data

Everything the model reads is in one Excel file, [`data/UCL_Data.xlsx`](data/UCL_Data.xlsx): 32 tables, about 338,000 rows. The first sheet explains each one.

- **Champions League:** results, line-ups, minutes for every player, cards, shots, xG.
- **Outside it:** every league game this season in the clubs' 16 leagues, the league tables, cups, the Europa and Conference Leagues, and every European top-division match since 2008. That's how the model knows how a team is doing at home.
- **Team Profiles:** how all 36 clubs play, before every matchday, with heat maps and player positions. Goals and chances for every club in 17 competitions since 2020.
- **Squads:** injuries, bans, market values and the strongest eleven for all 36 clubs.
- **Odds:** match odds, title odds and other people's forecasts.

Change a number, save, run `python update.py --no-download`, and the forecast changes with it. Every forecast and score is in [`outputs/UCL_Predictions.xlsx`](outputs/UCL_Predictions.xlsx).

---

## This round

Each edition looks one round ahead and one round back. Older rounds are in [`past_matchdays.md`](past_matchdays.md).

<!-- matchdays -->
<!-- matchday 7 -->
### Matchday 7 · 19–20 January 2027 · forecast

<!-- auto:forecast7 -->
*Forecast from data up to 26 December 2026. Early predictions: they will move as results, injuries and odds come in.*

My [25 December 2026 version](outputs/earlier_forecasts/matchday_07_2026-12-25) is still here, unchanged. Biggest moves since: Fenerbahçe to win against Villarreal, 44% to 45%; Bayern to win against Man Utd, 48% to 47%; Inter to win against Liverpool, 42% to 41%.

#### The table after matchday 7

![Predicted table after matchday 7](outputs/charts/matchday_07_table.png)

**My top 8 after it:** Real Madrid, Barcelona, PSG, Arsenal, Como, Aston Villa, Man City, Betis.

The real points so far, plus 3, 1 or 0 for my pick in each game. A pick is the likeliest result, and a draw is almost never the likeliest, so the real round will have more of them.

#### The games

| Match | My pick | Home | Draw | Away | Profile against profile (xG) | My odds | DraftKings |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| AEK Athens – Roma | 1-2 | 24% | 22% | 54% | 1.4 – 1.6 | 3.99 / 4.30 / 1.94 | 4.00 / 4.10 / 1.74 |
| Aston Villa – Dortmund | 2-1 | 51% | 23% | 26% | 1.7 – 1.2 | 1.89 / 4.35 / 4.15 | 2.00 / 3.70 / 3.35 |
| Bodø/Glimt – Atlético | 1-2 | 32% | 23% | 45% | 1.5 – 1.5 | 2.87 / 4.34 / 2.38 | 3.30 / 3.80 / 2.00 |
| Galatasaray – Feyenoord | 2-1 | 56% | 21% | 24% | 1.7 – 1.4 | 2.00 / 4.66 / 3.49 | 1.59 / 4.50 / 4.60 |
| Inter – Liverpool | 2-1 | 41% | 22% | 36% | 1.7 – 1.6 | 2.44 / 4.53 / 2.70 | 2.30 / 3.80 / 2.70 |
| Lille – Slovan Bratislava | 3-0 | 88% | 9% | 3% | 2.0 – 0.5 | 1.14 / 11.42 / 31.05 | 1.12 / 8.50 / 16.00 |
| Porto – Slavia Prague | 2-0 | 61% | 21% | 17% | 1.6 – 1.1 | 1.67 / 4.51 / 5.53 | 1.54 / 4.40 / 5.25 |
| Real Madrid – LASK | 3-0 | 90% | 7% | 3% | 2.4 – 1.0 | 1.09 / 16.91 / 36.60 | 1.11 / 10.00 / 14.00 |
| Stuttgart – Club Brugge | 2-1 | 50% | 21% | 30% | 1.9 – 1.6 | 2.06 / 4.76 / 3.29 | 1.91 / 4.10 / 3.25 |
| Como – PSG | 1-2 | 33% | 23% | 44% | 1.5 – 1.5 | 2.78 / 4.26 / 2.46 | 3.25 / 3.70 / 2.05 |
| Fenerbahçe – Villarreal | 2-1 | 45% | 23% | 32% | 1.5 – 1.5 | 2.13 / 4.51 / 3.23 | 2.25 / 3.60 / 2.85 |
| Lens – Man City | 1-2 | 15% | 18% | 67% | 1.3 – 1.9 | 5.69 / 5.43 / 1.56 | 6.50 / 5.25 / 1.38 |
| Man Utd – Bayern | 1-2 | 32% | 21% | 47% | 1.6 – 2.0 | 2.95 / 4.75 / 2.22 | 3.10 / 4.00 / 2.00 |
| Leipzig – Shakhtar | 2-0 | 66% | 19% | 15% | 1.9 – 1.1 | 1.51 / 5.02 / 7.27 | 1.48 / 4.80 / 5.50 |
| Betis – Arsenal | 0-1 | 20% | 23% | 57% | 1.1 – 1.6 | 5.80 / 4.60 / 1.64 | 4.00 / 3.75 / 1.80 |
| Sabah – Napoli | 1-2 | 13% | 17% | 70% | 1.0 – 2.2 | 7.02 / 5.74 / 1.46 | 6.50 / 5.25 / 1.37 |
| Sporting – Barcelona | 1-2 | 23% | 20% | 57% | 1.5 – 2.1 | 3.58 / 4.71 / 1.97 | 4.80 / 4.80 / 1.54 |
| Viking – PSV | 1-2 | 31% | 21% | 48% | 1.4 – 1.9 | 3.55 / 5.01 / 1.93 | 2.75 / 4.00 / 2.20 |

The percentages are the published forecast (model and market together). Profile against profile is the xG each side should create, penalties left out: what it usually makes against what the other usually allows. My odds come from the model alone, with no margin added.
<!-- /auto:forecast7 -->


---

<!-- matchday 6 -->
### Matchday 6 · 8–9 December 2026 · replayed

#### What happened
<!-- auto:result6 -->
- **Favourites won 6 of 18.** They were expected to take 32 points and took 25.
- **The table after it:** 6 of 8 right for the top 8, 22 of 24 for the top 24. The average club was 3.9 places off.
- **Biggest surprises:** Bayern 3-5 Slavia Prague (5%); Liverpool 1-2 Porto (14%); Roma 0-0 Sporting (20%).

<details><summary>All 18 games</summary>

| Match | My pick | Result | Home | Draw | Away |
|---|:-:|:-:|:-:|:-:|:-:|
| AEK Athens – Galatasaray | 2-1 | 3-3 | 41% | **25%** | 34% |
| Aston Villa – PSG | 1-2 | 1-1 | 30% | **22%** | 47% |
| Barcelona – Man City | 2-1 | 2-1 | **48%** | 21% | 31% |
| Bayern – Slavia Prague | 3-0 | 3-5 | 87% | 9% | **5%** |
| Man Utd – Leipzig | 2-1 | 1-1 | 54% | **21%** | 25% |
| Napoli – Club Brugge | 2-1 | 2-1 | **54%** | 21% | 25% |
| Roma – Sporting | 2-1 | 0-0 | 61% | **20%** | 19% |
| Viking – Feyenoord | 2-1 | 3-2 | **39%** | 22% | 39% |
| Villarreal – Sabah | 3-0 | 4-2 | **83%** | 11% | 7% |
| Arsenal – Real Madrid | 2-1 | 2-4 | 52% | 23% | **26%** |
| Dortmund – Inter | 1-2 | 2-1 | **36%** | 23% | 41% |
| LASK – Fenerbahçe | 1-2 | 2-2 | 33% | **24%** | 44% |
| Lens – Bodø/Glimt | 2-1 | 4-0 | **43%** | 22% | 34% |
| Liverpool – Porto | 2-0 | 1-2 | 67% | 19% | **14%** |
| PSV – Atlético | 1-2 | 1-1 | 34% | **23%** | 43% |
| Betis – Como | 1-2 | 0-0 | 35% | **25%** | 41% |
| Slovan Bratislava – Shakhtar | 0-1 | 0-3 | 18% | 24% | **58%** |
| Stuttgart – Lille | 2-1 | 0-1 | 50% | 23% | **27%** |

</details>
<!-- /auto:result6 -->

#### What I found
The worst round so far, for me and for the bookmakers. There were 7 draws where I expected about 4, and Bayern lost at home to Slavia Prague, a 5% result. Even without that game I'd only have matched giving every game the same odds.

After six rounds, Bayern are 5 points below what I predicted for them and Real Madrid 6 above. Those are the two clubs I've read worst.

---

<!-- /matchdays -->

## Limits
- It doesn't beat the bookmakers. It beats plain Elo ratings and giving every game the same odds.
- I don't know when the DraftKings prices for matchdays 1 to 6 were taken, so that comparison may not be fair to either side. From matchday 7 on, the time is saved with each price.
- For Czechia, Slovakia, Ukraine and Azerbaijan, 2025-26 league results are missing.
- Coach changes aren't in the model. Games under the old coach still count, though older games fade.
- Shakhtar and Sabah have few games with chance data, so for them the model leans on goals.
- The effect of missing regulars was tested with the players who really played, not with the injury news of the day. A star counts the same as any other regular with the same minutes.
- It doesn't know who might rest players.

## Run it
```bash
pip install -r requirements.txt
python update.py                  # new round: collect data, forecast, score, redraw
python update.py --no-download    # after editing the Excel file by hand
python update.py --style DIR      # also refresh the playing style data (3.6 GB, DIR = where it is kept)
```

New to the code? Start with [`CODE_GUIDE.md`](CODE_GUIDE.md).

## What's in here
```
data/        UCL_Data.xlsx, the only thing the model reads (sources in data/SOURCES.md)
pipeline/    scripts that collect the data and put it in the workbook
model/       the model, the tests, the simulator
outputs/     every forecast, the scores and the charts (older versions in earlier_forecasts/)
past_matchdays.md   the rounds before the last one
dashboard/   builds the file my Tableau dashboard reads
```

*Just for fun, not betting advice.*

*Yousuf Baddou, Economics & Political Science, Carleton University*
