"""
Run this once per round.

  python update.py                 collect new data, put it in data/UCL_Data.xlsx, forecast, score, redraw everything
  python update.py --style DIR     also refresh the playing style data first (3.6 GB download). DIR = the full style data, kept outside this folder
  python update.py --no-download   same, but only with what is already in the workbook (after editing it by hand)

Before a matchday it writes the forecast. After the matchday it scores that forecast and writes the next one.
Close the workbook in Excel first.
"""
import argparse, datetime as dt, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; os.environ.update(OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1")
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--no-download", action="store_true"); ap.add_argument("--style", metavar="DIR"); ap.add_argument("--asof", default=str(dt.date.today()), help="forecast date, YYYY-MM-DD"); a = ap.parse_args()


def run(*cmd):
    t = time.time(); print("\n>", " ".join(cmd), flush=True); ok = subprocess.run([sys.executable, *cmd], cwd=ROOT).returncode == 0
    print(f"  {'done' if ok else 'FAILED'} in {time.time() - t:.0f} s", flush=True); return ok


failed = []; style = Path(a.style or os.environ.get("STYLE_DATA", ROOT.parent / "UCL Style Data")).resolve(); os.environ["STYLE_DATA"] = str(style)
if not a.no_download:
    (ROOT / "cache/squads").mkdir(parents=True, exist_ok=True)
    for step in (["pipeline/collect_ucl.py"], ["pipeline/collect_season.py"], ["pipeline/add_dates.py"], ["pipeline/fetch_squads.py", "cache/squads"],
                 ["pipeline/build_squads.py", "cache/squads", "pipeline/downloads", a.asof]):
        if step[0].endswith("build_squads.py") and "pipeline/fetch_squads.py" in failed: continue
        if not run(*step): failed.append(step[0])
    if a.style and not run("pipeline/style/update_style.py", str(style)): failed.append("pipeline/style/update_style.py")
    if not run("pipeline/to_excel.py"): sys.exit("The workbook was not updated, so nothing else was run.")
    if not (style / "team_match.parquet").exists(): print(f"No style data in {style}, so the Team Profile sheets stay as they are.")
    elif os.name == "nt": print("The Team Profile sheets can only be rebuilt on Mac or Linux, so they stay as they are.")
    elif not run("model/profiles.py"): failed.append("model/profiles.py")
    elif not run("pipeline/to_excel.py"): sys.exit("The workbook was not updated, so nothing else was run.")
for step in (["model/test_simulate.py"], ["model/rounds.py", "--asof", a.asof], ["model/charts.py"], ["model/predictions_book.py"], ["dashboard/build.py"], ["model/readme.py"]):
    if not run(*step): sys.exit(f"Stopped at {step[0]}.")
if failed: print("\nThese downloads failed, so the workbook still has the older numbers for them:", ", ".join(failed))
