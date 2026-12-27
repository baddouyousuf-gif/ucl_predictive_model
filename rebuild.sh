#!/usr/bin/env bash
# Only needed to rebuild the match history and the past-season tests from scratch (about 25 minutes).
# The full style data must be in "../UCL Style Data", or set STYLE_DATA to its folder.
# For a normal round, use: python update.py
set -e
cd "$(dirname "$0")"
mkdir -p raw cache outputs
get() { [ -d "raw/$1" ] || GIT_LFS_SKIP_SMUDGE=1 git clone -q --depth 1 "https://github.com/$1" "raw/$1"; }
get schochastics/football-data
get xgabora/club-football-match-data-2000-2025
for r in champions-league europe austria england espana deutschland italy; do get "openfootball/$r"; done
export OPENBLAS_NUM_THREADS=1
python model/build_history.py          # one table of every match since 2008
python pipeline/to_excel.py --history  # into data/UCL_Data.xlsx
python model/features.py               # inputs for the tree models
python model/walkforward.py            # forecasts for past seasons, each using only earlier games
python model/blend.py                  # compare the ratings with the trees
python model/style_history.py --all    # what the team profiles expected, for every game since 2021
python model/chances.py                # set the weights of the forecast model
python model/test_style.py             # does playing style help?
python model/test_market.py            # against the bookmakers, with error ranges
python model/absences.py               # what missing regulars cost, and its test
python model/test_past_tables.py       # final tables of the last two seasons
python update.py --no-download
