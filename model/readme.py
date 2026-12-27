"""
Step 9. Refresh README.md from the saved forecasts.

Each edition looks one round ahead and one round back: the forecast for the next matchday, and what happened in the last one.
Older rounds move to past_matchdays.md. Only the text between <!-- auto:name --> and <!-- /auto:name --> is rewritten,
so the "What I found" notes stay as they were written.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from charts import favourites, fit, nice, day, PRED, OUT, ROOT
README, PAST = ROOT / "README.md", ROOT / "past_matchdays.md"
pc = lambda p: ">99%" if p > .995 else "<1%" if p < .005 else f"{100 * p:.0f}%"


def block(text, name, new):
    a, b = f"<!-- auto:{name} -->", f"<!-- /auto:{name} -->"
    if a not in text: raise SystemExit(f"README.md has no {a}")
    return text[:text.index(a) + len(a)] + "\n" + new.strip() + "\n" + text[text.index(b):]


def dates(d):
    a, b = pd.Timestamp(min(d)), pd.Timestamp(max(d))
    if a == b: return day(a)
    return f"{a.day}–{day(b)}" if a.month == b.month else f"{a.day} {a:%B} – {day(b)}"


def record(T, S):
    F = favourites(); p = S.pivot(index="matchday", columns="forecast", values="logloss"); q = 100 * np.exp(-p); acc = S.pivot(index="matchday", columns="forecast", values="acc")
    md = [m for m in p.index if m != "all"]; n = S[(S.matchday == "all") & (S.forecast == "blend")].games.iloc[0]
    rows = ["| Matchday | | Favourites won | Favourites' points: predicted | actual | Chance I gave what happened | Bookmakers | Same odds for every game |", "|:-:|---|:-:|:-:|:-:|:-:|:-:|:-:|"]
    kind = T.groupby("matchday").kind.first()
    for m in md: i = int(m); rows.append(f"| {i} | {kind[i]} | {acc.blend[m] * 18:.0f} of 18 | {F.expected[i]:.0f} | {F.won[i]:.0f} | {q.blend[m]:.0f}% | {q.market[m]:.0f}% | {q.average[m]:.0f}% |")
    rows.append(f"| **All** | | **{acc.blend['all'] * n:.0f} of {n}** | **{F.expected.sum():.0f}** | **{F.won.sum():.0f}** | **{q.blend['all']:.0f}%** | **{q.market['all']:.0f}%** | **{q.average['all']:.0f}%** |")
    x = [int(m) for m in md]; a, b, se = fit(x, q.blend[md]); g = q.blend[md].to_numpy() - q.average[md].to_numpy(); _, bg, sg = fit(x, g); sure = lambda v, s: abs(v) > 2.5 * s
    way = "better" if b > 0 else "worse"
    line = f"**Is it getting better or worse?** So far {way}: the chance I gave to what actually happened has {'gone up' if b > 0 else 'dropped'} by about {abs(b):.0f} points per matchday."
    base = np.polyfit(x, q.average[md], 1)[0]
    if base * b > 0: line += f" Part of that isn't the model: giving every game the same odds {'gained' if b > 0 else 'lost'} {abs(base):.1f} a matchday, so the results themselves got {'more' if b > 0 else 'less'} predictable."
    line += f" With {len(x)} matchdays, " + ("the trend is clear enough to take seriously." if sure(bg, sg) else "one odd round can still swing the line, so I wouldn't read much into it yet.")
    return "![Predicted against actual](outputs/charts/track_record.png)\n\n" + "\n".join(rows) + "\n\n" + line


def moved(md, m):
    """One line on the last forecast made on an earlier day, and the games that moved most since."""
    old = sorted((OUT / "earlier_forecasts").glob(f"matchday_{md:02d}_*"))
    if not old: return []
    o = pd.read_csv(old[-1] / f"matchday_{md:02d}_matches.csv"); x = m.merge(o[["home", "away", "blend_home", "blend_away"]], on=["home", "away"], suffixes=("", "_old")); x["by"] = (x.blend_home - x.blend_home_old).abs().combine((x.blend_away - x.blend_away_old).abs(), max)
    say = []
    for r in x.sort_values("by", ascending=False).head(3).itertuples():
        side, was, now = max((nice(r.home), r.blend_home_old, r.blend_home), (nice(r.away), r.blend_away_old, r.blend_away), key=lambda t: abs(t[2] - t[1]))
        if pc(was) != pc(now): say.append(f"{side} to win against {nice(r.away) if side == nice(r.home) else nice(r.home)}, {pc(was)} to {pc(now)}")
    when = day(old[-1].name[-10:]); path = old[-1].relative_to(ROOT).as_posix()
    return ["", f"My [{when} version]({path}) is still here, unchanged. " + ("Biggest moves since: " + "; ".join(say) + "." if say else "Nothing has moved since.")]


def forecast(md):
    """The round ahead: the games and the table after them. Chances for the end of the league phase stay in the predictions workbook."""
    b = PRED / f"matchday_{md:02d}"; info = json.load(open(f"{b}.json")); m = pd.read_csv(f"{b}_matches.csv"); m = m[m.matchday == md]
    t = pd.read_csv(f"{b}_table.csv").sort_values("place")
    out = [f"*Forecast from data up to {day(info['data_until'])}. Early predictions: they will move as results, injuries and odds come in.*", *moved(md, m), "",
           f"#### The table after matchday {md}", "", f"![Predicted table after matchday {md}](outputs/charts/matchday_{md:02d}_table.png)", "",
           f"**My top 8 after it:** {', '.join(nice(c) for c in t.club.head(8))}.", "", "The real points so far, plus 3, 1 or 0 for my pick in each game. A pick is the likeliest result, and a draw is almost never the likeliest, so the real round will have more of them.", "", "#### The games", ""]
    out += ["| Match | My pick | Home | Draw | Away | Profile against profile (xG) | My odds | DraftKings |", "|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|"]
    for r in m.itertuples():
        dk = f"{r.draftkings_home:.2f} / {r.draftkings_draw:.2f} / {r.draftkings_away:.2f}" if r.draftkings_home == r.draftkings_home else "–"
        out.append(f"| {nice(r.home)} – {nice(r.away)} | {r.pick_home_goals}-{r.pick_away_goals} | {pc(r.blend_home)} | {pc(r.blend_draw)} | {pc(r.blend_away)} | {r.profile_home_xg:.1f} – {r.profile_away_xg:.1f} | {r.our_odds_home:.2f} / {r.our_odds_draw:.2f} / {r.our_odds_away:.2f} | {dk} |")
    return "\n".join(out + ["", "The percentages are the published forecast (model and market together). Profile against profile is the xG each side should create, penalties left out: what it usually makes against what the other usually allows. My odds come from the model alone, with no margin added."])


def result(T, S, md):
    t = T[T.matchday == md].copy(); h = t[t.venue == "H"].copy(); r = S[(S.matchday == str(md)) & (S.forecast == "blend")].iloc[0]; F = favourites().loc[md]
    h["got"] = np.where(h.gf > h.ga, h.blend_win, np.where(h.gf == h.ga, h.blend_draw, h.blend_loss))
    g = lambda d: f"{nice(d.team)} {int(d.gf)}-{int(d.ga)} {nice(d.opponent)}"; k = lambda f, n: f"{int(((t.pred_pos <= n) & (t.actual_pos <= n)).sum())} of {n}"
    out = [f"- **Favourites won {r.acc * 18:.0f} of 18.** They were expected to take {F.expected:.0f} points and took {F.won:.0f}.",
           f"- **The table after it:** {k(t, 8)} right for the top 8, {k(t, 24)} for the top 24. The average club was {(t.pred_pos - t.actual_pos).abs().mean():.1f} places off.",
           "- **Biggest surprises:** " + "; ".join(f"{g(d)} ({pc(d.got)})" for d in h.sort_values("got").head(3).itertuples()) + "."]
    out += ["", f"<details><summary>All 18 games</summary>", "", "| Match | My pick | Result | Home | Draw | Away |", "|---|:-:|:-:|:-:|:-:|:-:|"]
    for d in h.sort_values(["date", "team"]).itertuples():
        w = 0 if d.gf > d.ga else 1 if d.gf == d.ga else 2; p = [pc(x) for x in (d.blend_win, d.blend_draw, d.blend_loss)]; p[w] = f"**{p[w]}**"
        out.append(f"| {nice(d.team)} – {nice(d.opponent)} | {int(d.pick_gf)}-{int(d.pick_ga)} | {int(d.gf)}-{int(d.ga)} | {' | '.join(p)} |")
    return "\n".join(out + ["", "</details>"])


def cut(text, md):
    """The section of one matchday, and the text without it."""
    a = text.index(f"<!-- matchday {md} -->"); ends = [text.find(x, a + 10) for x in ("<!-- matchday ", "<!-- /matchdays -->")]; b = min(e for e in ends if e > 0); return text[a:b], text[:a] + text[b:]


def has(text, md): return f"<!-- matchday {md} -->" in text
def add(text, section): return text.replace("<!-- matchdays -->\n", "<!-- matchdays -->\n" + section, 1)


def main():
    text, past = README.read_text(encoding="utf-8"), PAST.read_text(encoding="utf-8"); T = pd.read_csv(OUT / "tracking.csv"); S = pd.read_csv(OUT / "oos_this_season_scores.csv", dtype={"matchday": str})
    text = block(text, "record", record(T, S)); fixt = T.groupby("matchday").date.agg(list); kind = T.groupby("matchday").kind.first(); done = T.groupby("matchday").points.apply(lambda x: x.notna().all())
    ahead = next((m for m in done.index if not done[m]), None); back = max((m for m in done.index if done[m]), default=None); head = lambda m, k: f"<!-- matchday {m} -->\n### Matchday {m} · {dates(fixt[m])} · {k}\n\n"
    if ahead:
        text = block(text, "question", f"**Who wins on matchday {ahead}, and what does the {'final table look like' if ahead == 8 else 'table look like after it'}?**")
        if not has(text, ahead): text = add(text, head(ahead, "forecast") + f"<!-- auto:forecast{ahead} -->\n<!-- /auto:forecast{ahead} -->\n\n---\n\n")
        text = block(text, f"forecast{ahead}", forecast(ahead))
    else: text = block(text, "question", "**The league phase is over. How close was I?**")
    if back:
        if f"<!-- auto:result{back} -->" not in text:             # the round that was the forecast becomes the review
            if has(text, back): text = cut(text, back)[1]
            new = head(back, kind[back]) + f"#### What happened\n<!-- auto:result{back} -->\n<!-- /auto:result{back} -->\n\n#### What I found\n\n---\n\n"
            if ahead: sec, rest = cut(text, ahead); text = add(rest, sec + new)
            else: text = add(text, new)
        text = block(text, f"result{back}", result(T, S, back))
        for m in range(1, back):                                 # anything older moves to its own page
            if has(text, m): sec, text = cut(text, m); past = add(past, sec) if not has(past, m) else past
        if not cut(text, back)[0].split("#### What I found")[-1].split("---")[0].strip(): print(f"Still to write in README.md: 'What I found' for matchday {back}")
    for m in range(1, back or 1):
        if has(past, m): past = block(past, f"result{m}", result(T, S, m))
    README.write_text(text, encoding="utf-8"); PAST.write_text(past, encoding="utf-8"); print("README.md updated")


if __name__ == "__main__":
    main()
