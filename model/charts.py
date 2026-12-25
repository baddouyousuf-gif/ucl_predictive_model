"""Step 7. Every chart in outputs/charts, drawn from the saved forecasts and scores."""
import json, sys
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT / "outputs"; PRED = OUT / "predictions"; C = OUT / "charts"
INK, MUTE, GRID, BLUE, ORANGE, GREY = "#191919", "#666666", "#e7e7e7", "#257de0", "#f47230", "#c2c2c2"
SHORT = {"Paris Saint-Germain": "PSG", "Borussia Dortmund": "Dortmund", "Manchester City": "Man City", "Manchester United": "Man Utd", "Bayern Munich": "Bayern",
         "Atletico Madrid": "Atlético", "Real Betis": "Betis", "Sporting CP": "Sporting", "Inter Milan": "Inter", "Fenerbahce": "Fenerbahçe", "Bodo/Glimt": "Bodø/Glimt",
         "RB Leipzig": "Leipzig", "VfB Stuttgart": "Stuttgart", "PSV Eindhoven": "PSV", "Shakhtar Donetsk": "Shakhtar"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": MUTE, "xtick.color": MUTE, "ytick.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY, "axes.axisbelow": True, "figure.dpi": 160})
nice = lambda t: SHORT.get(t, t)


def day(s): d = pd.Timestamp(s); return f"{d.day} {d:%B %Y}"
def title(fig, t, s, y=.985, gap=.033): fig.text(.012, y, t, size=13, weight="bold", va="top"); fig.text(.012, y - gap, s, size=9, color=MUTE, va="top")


def table(md):
    """The predicted table after a matchday, laid out like the live one."""
    info = json.load(open(PRED / f"matchday_{md:02d}.json")); after = md
    d = pd.read_csv(PRED / f"matchday_{md:02d}_table.csv").sort_values("place"); T = pd.read_csv(OUT / "tracking.csv")
    prev = T[(T.matchday == md - 1)].set_index("team").actual_pos
    bg, line, w, m = "#202124", "#3c4043", "#e8eaed", "#9aa0a6"; n = len(d)
    fig = plt.figure(figsize=(10.4, 13.2), facecolor=bg); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 104); ax.set_ylim(n + 2.2, -3.6); ax.axis("off")
    ax.text(2, -2.7, f"Predicted table after matchday {after}", size=15, weight="bold", color=w, va="center")
    ax.text(2, -1.65, f"Forecast from data up to {day(info['data_until'])}. Real points so far plus my pick for each game. The ranges come from 100,000 simulations.", size=8.5, color=m, va="center")
    cols = dict(mp=(34, "MP"), w=(39, "W"), d=(44, "D"), l=(49, "L"), gf=(54.5, "GF"), ga=(60, "GA"), gd=(66, "GD"), pts=(72, "Pts"))
    ax.text(5, -.55, "Club", size=8.5, color=m, va="center")
    for x, l in cols.values(): ax.text(x, -.55, l, size=8.5, color=w if l == "Pts" else m, ha="right", va="center", weight="bold" if l == "Pts" else None)
    ax.text(79, -.55, "Now", size=8.5, color=m, ha="right", va="center"); X = lambda p: 82 + (p - 1) * 14 / 35
    ax.text(82, -.55, "8 in 10 chance of being", size=8.5, color=m, va="center")
    for i, r in enumerate(d.itertuples()):
        y = i + .45; c = "#4285f4" if r.place <= 8 else "#fa7b17" if r.place <= 24 else "#5f6368"
        ax.plot([1, 1], [y - .43, y + .43], color=c, lw=3, solid_capstyle="butt"); ax.plot([2, 103], [y + .5, y + .5], color=line, lw=.6)
        ax.text(5, y, r.place, color=w, ha="right", va="center", size=9.5); ax.text(7, y, nice(r.club), color=w, va="center", size=9.5, weight="bold")
        for k, (x, _) in cols.items():
            v = getattr(r, k); ax.text(x, y, f"{v:+d}" if k == "gd" and v else f"{v}", color=w, ha="right", va="center", size=9, weight="bold" if k == "pts" else None)
        if r.club in prev and prev[r.club] == prev[r.club]: ax.text(79, y, int(prev[r.club]), color=m, ha="right", va="center", size=9)
        ax.plot([X(1), X(36)], [y, y], color=line, lw=1); ax.plot([X(r.place_low), X(r.place_high)], [y, y], color=c, lw=4, solid_capstyle="round"); ax.plot(X(r.place), y, "o", color=w, ms=4)
        a, b = int(round(r.place_low)), int(round(r.place_high)); ax.text(103, y, f"{a}" if a == b else f"{a}–{b}", color=w, ha="right", va="center", size=8.5)
    for x, c, l in ((2, "#4285f4", "Top 8: round of 16"), (24, "#fa7b17", "9 to 24: play-offs"), (45, "#5f6368", "Out")):
        ax.plot([x, x + 2], [n + 1.2] * 2, color=c, lw=4, solid_capstyle="round"); ax.text(x + 3, n + 1.2, l, color=m, size=8.5, va="center")
    fig.savefig(C / f"matchday_{md:02d}_table.png", facecolor=bg); plt.close(fig)


def favourites():
    """Points each matchday's 18 favourites were expected to win, and what they won."""
    T = pd.read_csv(OUT / "tracking.csv"); T = T[T.points.notna()].copy(); T["x"] = 3 * T.blend_win + T.blend_draw; T["v"] = T.blend_win - T.blend_loss
    F = T[T.v > 0]; return F.groupby("matchday").agg(expected=("x", "sum"), won=("points", "sum"))


def fit(x, y):
    """Straight line and its standard error."""
    x, y = np.asarray(x, float), np.asarray(y, float); b, a = np.polyfit(x, y, 1); r = y - a - b * x
    return a, b, np.sqrt((r ** 2).sum() / max(len(x) - 2, 1) / ((x - x.mean()) ** 2).sum())


def record():
    F = favourites(); S = pd.read_csv(OUT / "oos_this_season_scores.csv"); S = S[S.matchday != "all"].assign(matchday=lambda d: d.matchday.astype(int)); Q = 100 * np.exp(-S.pivot(index="matchday", columns="forecast", values="logloss"))
    kind = pd.read_csv(OUT / "tracking.csv").groupby("matchday").kind.first(); md = F.index.to_numpy(); live = [m for m in md if kind[m] == "live"]
    fig, axs = plt.subplots(1, 2, figsize=(12, 5)); fig.subplots_adjust(.05, .11, .985, .77, wspace=.14)
    ax = axs[0]; ax.plot(md, F.expected, color=BLUE, lw=2, marker="o", ms=8, mec="white", label="Predicted"); ax.plot(md, F.won, color=ORANGE, lw=2, marker="D", ms=8, mec="white", label="Actual")
    ax.set_title("Points won by the favourites", loc="left", size=10.5, weight="bold", pad=18); ax.text(0, 1.02, "18 favourites each matchday, 54 points available", transform=ax.transAxes, size=8.5, color=MUTE); ax.set_ylim(0, 54); ax.legend(frameon=False, loc="lower left", ncol=2)
    for m in md: up = F.expected[m] >= F.won[m]; ax.annotate(f"{F.expected[m]:.0f}", (m, F.expected[m]), (0, 9 if up else -16), textcoords="offset points", ha="center", size=8, color=MUTE); ax.annotate(f"{F.won[m]:.0f}", (m, F.won[m]), (0, -16 if up else 9), textcoords="offset points", ha="center", size=8, color=INK, weight="bold")
    ax = axs[1]
    for k, c, mk, l in (("average", GREY, "s", "Same odds for every game"), ("market", ORANGE, "D", "Betting market"), ("blend", BLUE, "o", "My forecast")): ax.plot(Q.index, Q[k], color=c, lw=2, marker=mk, ms=8, mec="white", label=l)
    if len(md) > 2: a, b, _ = fit(md, Q.blend); ax.plot(md, a + b * md, color=BLUE, lw=1.4, ls=(0, (5, 4)), label="My trend")
    ax.set_title("Average chance given to what actually happened, %", loc="left", size=10.5, weight="bold", pad=18); ax.text(0, 1.02, "Higher is better", transform=ax.transAxes, size=8.5, color=MUTE); ax.set_ylim(20, 62); ax.legend(frameon=False, loc="upper right", ncol=2)
    for ax in axs:
        ax.set_xticks(md); ax.set_xlabel("Matchday"); ax.grid(axis="y", color=GRID, lw=.7); ax.tick_params(length=0); ax.set_xlim(.7, md.max() + .3)
        if live: ax.axvline(min(live) - .5, color=GREY, lw=1, ls=":")
    note = "Matchdays 1 to 6 were replayed afterwards, using only what was known before each one." + (" Live from matchday 7 (dotted line)." if live else ""); title(fig, "Predicted against actual", note, gap=.055); fig.savefig(C / "track_record.png"); plt.close(fig)


def calibration():
    d = pd.read_csv(OUT / "past_european_games.csv"); q = d[["win", "draw", "loss"]].to_numpy(); diff = (d.home_goals - d.away_goals).to_numpy()
    Y = np.c_[diff > 0, diff == 0, diff < 0].astype(float); q, Y = q.ravel(), Y.ravel(); g = pd.DataFrame(dict(k=np.minimum((q * 20).astype(int), 18), q=q, y=Y)).groupby("k").agg(q=("q", "mean"), y=("y", "mean"), n=("y", "size")); g = g[g.n >= 40]
    fig, ax = plt.subplots(figsize=(6, 5.8)); fig.subplots_adjust(.12, .1, .97, .87); ax.plot([0, 100], [0, 100], color=GREY, lw=1); se = 100 * 1.96 * np.sqrt(g.y * (1 - g.y) / g.n)
    ax.errorbar(100 * g.q, 100 * g.y, se, fmt="o", color=BLUE, ms=7, mec="white", elinewidth=1.2); ax.set_xlabel("Chance the model gave, %"); ax.set_ylabel("How often it happened, %"); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.grid(color=GRID, lw=.7); ax.tick_params(length=0)
    title(fig, "Are the model's percentages honest?", f"{len(d):,} European games, 2022-23 to 2025-26, each forecast from earlier games only.\nOn the line = things happen as often as the model says."); fig.savefig(C / "calibration.png"); plt.close(fig); g.round(4).to_csv(OUT / "calibration.csv")


if __name__ == "__main__":
    C.mkdir(exist_ok=True); last = max(int(f.stem[-2:]) for f in PRED.glob("matchday_??.json"))
    table(last)
    record()
    if not (C / "calibration.png").exists() or "--all" in sys.argv: calibration()
