"""Match the club names of the style data to the names in match_history, by shared dates and scores, not by spelling.

A pair counts once for every game with the same score on the same day (or a day apart). Real pairs share nearly all of their games.
"""
from collections import Counter, defaultdict
import pandas as pd
from rapidfuzz import fuzz
from unidecode import unidecode


def link(g, m):
    """g: style games (one row per club). m: match table. Returns {style name: match_history name}; clubs that can't be placed are left out."""
    m = m[m.date >= g.date.min() - pd.Timedelta(days=2)]; look = defaultdict(list)
    for r in m.itertuples(): look[(r.date, r.hg, r.ag)].append((r.home, r.away))
    h = g[g.venue > 0]; votes, n = defaultdict(Counter), Counter()
    neutral = g[(g.venue == 0) & (g.team < g.opp)]
    for r in pd.concat([h, neutral]).itertuples():
        n[r.team] += 1; n[r.opp] += 1
        for k in (0, 1, -1):
            c = look.get((r.date + pd.Timedelta(days=k), r.goals, r.goals_against), [])
            for a, b in c: votes[r.team][a] += 1 / len(c); votes[r.opp][b] += 1 / len(c)
    clean = lambda x: unidecode(x.split(" (")[0]).lower(); out = {}
    for t in n:                                                   # two names in the style data may be one club
        if not votes[t]: continue
        sim = {c: fuzz.WRatio(clean(t), clean(c)) for c in votes[t]}; c = max(votes[t], key=lambda c: votes[t][c] / n[t] + .5 * sim[c] / 100)
        if sim[c] >= 80 or (votes[t][c] / n[t] >= .3 and n[t] >= 10): out[t] = c
    return out
