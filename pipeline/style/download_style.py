"""Download the match event files the style tables are built from.

Usage: python pipeline/style/download_style.py RAW_DIR

Source: the public release "opta-latest" of github.com/peteowen1/pannadata (Opta match data). About 3.6 GB.
Files already as new as the release are not fetched again. Do not put RAW_DIR inside the repo: the data is not ours to share.
"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://github.com/peteowen1/pannadata/releases/download/opta-latest/"
LEAGUES = ["UCL", "UEL", "Conference_League", "EPL", "La_Liga", "Bundesliga", "Serie_A", "Ligue_1", "Eredivisie", "Primeira_Liga", "Super_Lig",
           "Belgian_First_Division", "Austrian_Bundesliga", "Greek_Super_League", "Eliteserien", "Czech_Liga", "Slovak_Liga"]
FILES = ["opta_fixtures", "opta_shot_events", "opta_lineups", "opta_player_stats", *[f"events_{x}" for x in LEAGUES]]


def fetch(name):
    path = RAW / f"{name}.parquet"; tmp = path.with_suffix(".part")
    newer = ["-z", str(path)] if path.exists() else []
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-R", *newer, "-o", str(tmp), BASE + path.name], check=True)
    if tmp.exists() and tmp.stat().st_size: tmp.replace(path); return f"{name}: downloaded"
    tmp.unlink(missing_ok=True); return f"{name}: already up to date"


if __name__ == "__main__":
    RAW = Path(sys.argv[1]); RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(fetch, FILES): print(line, flush=True)
