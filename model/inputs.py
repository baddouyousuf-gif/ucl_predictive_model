"""Two inputs to the forecast: known absences, and the goal rates and team ratings behind the bookmakers' prices."""
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import least_squares
sys.path.insert(0, str(Path(__file__).parent))
import engine as E, metrics as mt, simulate as S, workbook
ROOT = E.ROOT


def devig(o):
    """Chances behind the odds: raise each price to the power that makes them add up to one."""
    q = 1 / np.asarray(o, float); k = np.ones(len(q))
    for _ in range(60):
        f = (q ** k[:, None]).sum(1) - 1; g = (q ** k[:, None] * np.log(q)).sum(1); k -= f / g
    return q ** k[:, None]


def absences(teams):
    """How much of each club's strongest eleven (by market value) is expected to miss each matchday.

    A missing player is replaced by the most valuable available club-mate in his position. The change counts only in
    proportion to the minutes he has played this season: if he was already out, the ratings have already seen it.
    """
    q = workbook.table("squads_availability"); q["value"] = q.market_value_eur_m.fillna(q.market_value_eur_m.median())
    q["minutes_share"] = q.minutes_share.fillna(0).clip(0, 1); out = {}; full = {}
    for t, g in q.groupby("team"):
        xi = g[g.in_strongest_xi == 1]; full[t] = xi.value.sum()
        for md in (7, 8):
            c = f"out_md{md}"; loss = 0.0
            for _, p in xi[xi[c].fillna(0) > 0].iterrows():
                b = g[(g.in_strongest_xi == 0) & (g.position == p.position) & (g[c].fillna(0) < .5)].value.max()
                loss += p[c] * p.minutes_share * max(p.value - (b if b == b else p.value * .3), 0)
            out[(t, md)] = np.log(1 - loss / full[t])
    return out, pd.Series(full).reindex(teams)


def implied_rates(o, rho):
    """Goal rates that reproduce a firm's win/draw/loss and over/under prices."""
    P = devig(o[["home_odds", "draw_odds", "away_odds"]]); ov = 1 / o.over_odds / (1 / o.over_odds + 1 / o.under_odds)
    tot = mt.G[:, None] + mt.G[None, :]; out = []
    for p, x, line in zip(P, ov, o.total_line):
        def f(b):
            M = mt.grid([np.exp(b[0])], [np.exp(b[1])], rho)[0]
            return [np.tril(M, -1).sum() - p[0], np.triu(M, 1).sum() - p[2], .5 * (M[tot > line].sum() - x)]
        out.append(least_squares(f, [.5, .2]).x)
    return np.array(out), P


def market_ratings(o, lam, ATT, DFN, teams):
    """Team ratings behind the prices of matchdays 1-7, pulled towards our own ratings where prices say little."""
    ix = {t: i for i, t in enumerate(teams)}; k = len(teams); h, a = o.home.map(ix).to_numpy(), o.away.map(ix).to_numpy(); n = len(o)
    X = np.zeros((2 * n, 2 * k + 2)); r = np.arange(n)
    X[r, h] = 1; X[r, k + a] = -1; X[n + r, a] = 1; X[n + r, k + h] = -1; X[:, -2] = 1; X[:n, -1] = .5; X[n:, -1] = -.5
    w = np.tile(.5 ** ((o.matchday.max() - o.matchday.to_numpy()) / 4), 2) / .12 ** 2
    prior = np.r_[ATT, DFN, .2, .3]; pr = np.r_[np.full(2 * k, 1 / .25 ** 2), 1, 1]
    b = prior + np.linalg.solve(X.T @ (X * w[:, None]) + np.diag(pr), X.T @ (w * (np.r_[lam[:, 0], lam[:, 1]] - X @ prior)))
    return b[:k], b[k:2 * k], b[-2], b[-1]
